"""Spotter - API de deteccion de caidas masivas a partir de incidencias."""

import os
from contextlib import asynccontextmanager
from pathlib import Path
from datetime import datetime
from enum import Enum

from fastapi import BackgroundTasks, FastAPI, HTTPException, Query, Response
from fastapi.staticfiles import StaticFiles
from prometheus_client import Counter
from prometheus_fastapi_instrumentator import Instrumentator
from pydantic import BaseModel, Field

import ia
from db import get_conn, init_db

# Una zona tiene una posible caida masiva si recibe UMBRAL_MASIVA incidencias
# del mismo tipo en los ultimos VENTANA_MINUTOS minutos.
VENTANA_MINUTOS = int(os.getenv("VENTANA_MINUTOS", "10"))
UMBRAL_MASIVA = int(os.getenv("UMBRAL_MASIVA", "15"))

# Metrica de negocio: cuantas incidencias llegan, por servicio y por zona.
# Prometheus la usa para dibujar las graficas y para detectar las caidas masivas.
INCIDENCIAS_TOTAL = Counter(
    "spotter_incidencias_total",
    "Incidencias recibidas por tipo de servicio y codigo postal",
    ["tipo", "codigo_postal"],
)

INCIDENCIAS_CERRADAS = Counter("spotter_incidencias_cerradas_total", "Incidencias cerradas por soporte")

# Metrica de la IA: incidencias ya clasificadas, por categoria y prioridad
INCIDENCIAS_CLASIFICADAS = Counter(
    "spotter_incidencias_clasificadas_total",
    "Incidencias clasificadas por la IA, por categoria y prioridad",
    ["categoria", "prioridad"],
)


class TipoServicio(str, Enum):
    fibra = "fibra"
    movil = "movil"
    fijo = "fijo"
    tv = "tv"


class EstadoIncidencia(str, Enum):
    abierta = "abierta"      # recien creada
    reabierta = "reabierta"  # se cerro y ha vuelto a abrirse
    cerrada = "cerrada"


class NuevoEstado(str, Enum):
    """Estados que soporte puede asignar a mano (una incidencia nace siempre abierta)."""

    cerrada = "cerrada"
    reabierta = "reabierta"



class IncidenciaNueva(BaseModel):
    """Datos que envia el cliente al abrir una incidencia."""

    tipo: TipoServicio
    codigo_postal: str = Field(pattern=r"^\d{5}$", examples=["28005"])
    descripcion: str = Field(min_length=3, max_length=500, examples=["Sin internet desde esta mañana"])


class Incidencia(IncidenciaNueva):
    """Incidencia tal y como queda guardada."""

    id: int
    estado: str
    creada_en: datetime
    # Los rellena la IA en segundo plano; mientras tanto (o si la IA esta desactivada) valen null
    categoria: str | None = None
    prioridad: str | None = None
    cerrada_en: datetime | None = None
    ultimo_comentario: str | None = None


COMENTARIO = Field(min_length=3, max_length=500, examples=["Averia en la central resuelta por el tecnico"])


class CambioEstado(BaseModel):
    """Cuerpo de PATCH /incidencias/{id}: cerrar o reabrir una incidencia, siempre con un comentario."""

    estado: NuevoEstado
    comentario: str = COMENTARIO


class CierreEnBloque(BaseModel):
    """Cuerpo de POST /incidencias/cerrar: resolver de una vez una averia de una zona."""

    codigo_postal: str = Field(pattern=r"^\d{5}$", examples=["28005"])
    tipo: TipoServicio | None = None
    comentario: str = COMENTARIO


class CambioHistorial(BaseModel):
    estado: EstadoIncidencia
    comentario: str
    creado_en: datetime


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()  # al arrancar, se asegura de que la tabla existe
    yield


app = FastAPI(
    title="Spotter",
    description="Detecta posibles caidas masivas a partir de las incidencias de clientes.",
    version="0.9.0",
    lifespan=lifespan,
)

# Metricas tecnicas (peticiones, latencia...) y endpoint /metrics para Prometheus
Instrumentator().instrument(app).expose(app, include_in_schema=False)


@app.get("/health")
def health():
    """Healthcheck para Docker y para las sondas de Kubernetes."""
    return {"status": "ok"}


def clasificar_y_guardar(id_incidencia: int, tipo: str, descripcion: str):
    """Tarea en segundo plano: pide la clasificacion a la IA y la guarda."""
    resultado = ia.clasificar(tipo, descripcion)
    if resultado is None:
        return
    with get_conn() as conn:
        conn.execute(
            "UPDATE incidencias SET categoria = %s, prioridad = %s WHERE id = %s",
            (resultado["categoria"], resultado["prioridad"], id_incidencia),
        )
    INCIDENCIAS_CLASIFICADAS.labels(**resultado).inc()


@app.post("/incidencias", response_model=Incidencia, status_code=201)
def crear_incidencia(incidencia: IncidenciaNueva, tareas: BackgroundTasks):
    """Registra una incidencia nueva. Si la IA esta activada, se clasifica en segundo plano."""
    with get_conn() as conn:
        fila = conn.execute(
            """
            INSERT INTO incidencias (tipo, codigo_postal, descripcion)
            VALUES (%s, %s, %s)
            RETURNING *
            """,
            (incidencia.tipo.value, incidencia.codigo_postal, incidencia.descripcion),
        ).fetchone()
    INCIDENCIAS_TOTAL.labels(tipo=incidencia.tipo.value, codigo_postal=incidencia.codigo_postal).inc()
    if ia.IA_ACTIVADA:
        tareas.add_task(clasificar_y_guardar, fila["id"], incidencia.tipo.value, incidencia.descripcion)
    return fila


@app.get("/incidencias", response_model=list[Incidencia])
def listar_incidencias(
    respuesta: Response,
    codigo_postal: str | None = None,
    tipo: TipoServicio | None = None,
    categoria: str | None = None,
    prioridad: str | None = None,
    estado: list[EstadoIncidencia] | None = Query(default=None),
    limite: int = Query(default=50, ge=1, le=500),
):
    """Busca incidencias, de la mas reciente a la mas antigua.

    Todos los filtros son opcionales y se combinan entre si. `estado` admite varios
    valores (por ejemplo ?estado=abierta&estado=reabierta para las pendientes). La cabecera
    X-Total-Count indica cuantas incidencias cumplen los filtros en total,
    aunque solo se devuelvan las `limite` mas recientes.
    """
    condiciones, parametros = [], []
    for columna, valor in [
        ("codigo_postal", codigo_postal),
        ("tipo", tipo.value if tipo else None),
        ("categoria", categoria),
        ("prioridad", prioridad),
    ]:
        if valor:
            condiciones.append(f"{columna} = %s")  # el nombre de columna sale de esta lista fija, no del usuario
            parametros.append(valor)
    if estado:
        condiciones.append("estado = ANY(%s)")
        parametros.append([e.value for e in estado])
    donde = " WHERE " + " AND ".join(condiciones) if condiciones else ""

    with get_conn() as conn:
        total = conn.execute(f"SELECT COUNT(*) AS n FROM incidencias{donde}", parametros).fetchone()["n"]
        filas = conn.execute(
            f"SELECT * FROM incidencias{donde} ORDER BY creada_en DESC LIMIT %s", [*parametros, limite]
        ).fetchall()
    respuesta.headers["X-Total-Count"] = str(total)
    return filas


@app.patch("/incidencias/{id_incidencia}", response_model=Incidencia)
def cambiar_estado(id_incidencia: int, cambio: CambioEstado):
    """Cierra o reabre una incidencia. El comentario queda en su historial.

    Solo se puede reabrir una incidencia cerrada, y no se puede cerrar una que ya lo esta (409).
    """
    with get_conn() as conn:
        actual = conn.execute("SELECT estado FROM incidencias WHERE id = %s", (id_incidencia,)).fetchone()
        if actual is None:
            raise HTTPException(status_code=404, detail=f"No existe la incidencia {id_incidencia}")
        if cambio.estado == NuevoEstado.cerrada and actual["estado"] == "cerrada":
            raise HTTPException(status_code=409, detail=f"La incidencia {id_incidencia} ya esta cerrada")
        if cambio.estado == NuevoEstado.reabierta and actual["estado"] != "cerrada":
            raise HTTPException(status_code=409, detail="Solo se puede reabrir una incidencia cerrada")

        fila = conn.execute(
            """
            UPDATE incidencias
            SET estado = %s,
                cerrada_en = CASE WHEN %s = 'cerrada' THEN now() ELSE NULL END,
                ultimo_comentario = %s
            WHERE id = %s
            RETURNING *
            """,
            (cambio.estado.value, cambio.estado.value, cambio.comentario, id_incidencia),
        ).fetchone()
        conn.execute(
            "INSERT INTO historial_incidencias (incidencia_id, estado, comentario) VALUES (%s, %s, %s)",
            (id_incidencia, cambio.estado.value, cambio.comentario),
        )
    if cambio.estado == NuevoEstado.cerrada:
        INCIDENCIAS_CERRADAS.inc()
    return fila


@app.get("/incidencias/{id_incidencia}/historial", response_model=list[CambioHistorial])
def historial(id_incidencia: int):
    """Cambios de estado de una incidencia, del mas antiguo al mas reciente."""
    with get_conn() as conn:
        existe = conn.execute("SELECT 1 FROM incidencias WHERE id = %s", (id_incidencia,)).fetchone()
        if existe is None:
            raise HTTPException(status_code=404, detail=f"No existe la incidencia {id_incidencia}")
        return conn.execute(
            "SELECT estado, comentario, creado_en FROM historial_incidencias WHERE incidencia_id = %s ORDER BY id",
            (id_incidencia,),
        ).fetchall()


@app.post("/incidencias/cerrar")
def cerrar_en_bloque(cierre: CierreEnBloque):
    """Cierra todas las incidencias pendientes (abiertas o reabiertas) de una zona (y, si se indica, de un servicio)
    con el mismo comentario. Pensado para cuando se resuelve una averia masiva."""
    filtro = "estado IN ('abierta', 'reabierta') AND codigo_postal = %s"
    parametros = [cierre.comentario, cierre.codigo_postal]
    if cierre.tipo:
        filtro += " AND tipo = %s"
        parametros.append(cierre.tipo.value)
    with get_conn() as conn:
        cerradas = conn.execute(
            f"""
            WITH cerradas AS (
                UPDATE incidencias
                SET estado = 'cerrada', cerrada_en = now(), ultimo_comentario = %s
                WHERE {filtro}
                RETURNING id
            )
            INSERT INTO historial_incidencias (incidencia_id, estado, comentario)
            SELECT id, 'cerrada', %s FROM cerradas
            """,
            [*parametros, cierre.comentario],
        ).rowcount
    INCIDENCIAS_CERRADAS.inc(cerradas)
    return {
        "codigo_postal": cierre.codigo_postal,
        "tipo": cierre.tipo.value if cierre.tipo else None,
        "cerradas": cerradas,
    }


@app.post("/incidencias/clasificar-pendientes")
def clasificar_pendientes(tareas: BackgroundTasks, limite: int = Query(default=200, ge=1, le=500)):
    """Manda a la IA, en segundo plano, las incidencias que se quedaron sin clasificar
    (por ejemplo, las creadas antes de activar la IA o cuando Bedrock fallo)."""
    if not ia.IA_ACTIVADA:
        raise HTTPException(status_code=409, detail="La clasificacion con IA esta desactivada (IA_ACTIVADA=false)")
    with get_conn() as conn:
        filas = conn.execute(
            "SELECT id, tipo, descripcion FROM incidencias WHERE categoria IS NULL ORDER BY creada_en DESC LIMIT %s",
            (limite,),
        ).fetchall()
    for fila in filas:
        tareas.add_task(clasificar_y_guardar, fila["id"], fila["tipo"], fila["descripcion"])
    return {"en_cola": len(filas)}


@app.get("/masivas")
def caidas_masivas():
    """Averias masivas activas: zonas y servicios que superan el umbral de incidencias
    PENDIENTES (abiertas o reabiertas) en la ventana de tiempo. Al cerrarlas, la zona deja de aparecer."""
    with get_conn() as conn:
        filas = conn.execute(
            """
            SELECT codigo_postal, tipo, COUNT(*) AS incidencias
            FROM incidencias
            WHERE estado IN ('abierta', 'reabierta')
              AND creada_en >= now() - %s * INTERVAL '1 minute'
            GROUP BY codigo_postal, tipo
            HAVING COUNT(*) >= %s
            ORDER BY incidencias DESC
            """,
            (VENTANA_MINUTOS, UMBRAL_MASIVA),
        ).fetchall()
    return {
        "ventana_minutos": VENTANA_MINUTOS,
        "umbral": UMBRAL_MASIVA,
        "masivas": filas,
    }


# Panel web de soporte (app/static), servido en la raiz "/".
# Se monta al final para que las rutas de la API tengan prioridad.
app.mount("/", StaticFiles(directory=Path(__file__).parent / "static", html=True), name="panel")
