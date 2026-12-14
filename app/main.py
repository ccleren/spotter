"""Spotter - API de deteccion de caidas masivas a partir de incidencias."""

import os
from contextlib import asynccontextmanager
from datetime import datetime
from enum import Enum

from fastapi import BackgroundTasks, FastAPI, Query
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


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()  # al arrancar, se asegura de que la tabla existe
    yield


app = FastAPI(
    title="Spotter",
    description="Detecta posibles caidas masivas a partir de las incidencias de clientes.",
    version="0.4.0",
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
    codigo_postal: str | None = None,
    tipo: TipoServicio | None = None,
    prioridad: str | None = None,
    limite: int = Query(default=50, ge=1, le=500),
):
    """Lista las incidencias mas recientes, con filtros opcionales por zona, tipo y prioridad."""
    consulta = "SELECT * FROM incidencias WHERE 1=1"
    parametros = []
    if codigo_postal:
        consulta += " AND codigo_postal = %s"
        parametros.append(codigo_postal)
    if tipo:
        consulta += " AND tipo = %s"
        parametros.append(tipo.value)
    if prioridad:
        consulta += " AND prioridad = %s"
        parametros.append(prioridad)
    consulta += " ORDER BY creada_en DESC LIMIT %s"
    parametros.append(limite)

    with get_conn() as conn:
        return conn.execute(consulta, parametros).fetchall()


@app.get("/masivas")
def caidas_masivas():
    """Zonas y servicios que superan el umbral de incidencias en la ventana de tiempo."""
    with get_conn() as conn:
        filas = conn.execute(
            """
            SELECT codigo_postal, tipo, COUNT(*) AS incidencias
            FROM incidencias
            WHERE creada_en >= now() - %s * INTERVAL '1 minute'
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
