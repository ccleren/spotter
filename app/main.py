"""Spotter - API de deteccion de caidas masivas a partir de incidencias."""

import os
from contextlib import asynccontextmanager
from datetime import datetime
from enum import Enum

from fastapi import FastAPI, Query
from pydantic import BaseModel, Field

from db import get_conn, init_db

# Una zona tiene una posible caida masiva si recibe UMBRAL_MASIVA incidencias
# del mismo tipo en los ultimos VENTANA_MINUTOS minutos.
VENTANA_MINUTOS = int(os.getenv("VENTANA_MINUTOS", "10"))
UMBRAL_MASIVA = int(os.getenv("UMBRAL_MASIVA", "15"))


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


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()  # al arrancar, se asegura de que la tabla existe
    yield


app = FastAPI(
    title="Spotter",
    description="Detecta posibles caidas masivas a partir de las incidencias de clientes.",
    version="0.2.0",
    lifespan=lifespan,
)


@app.get("/health")
def health():
    """Healthcheck para Docker y para las sondas de Kubernetes."""
    return {"status": "ok"}


@app.post("/incidencias", response_model=Incidencia, status_code=201)
def crear_incidencia(incidencia: IncidenciaNueva):
    """Registra una incidencia nueva."""
    with get_conn() as conn:
        fila = conn.execute(
            """
            INSERT INTO incidencias (tipo, codigo_postal, descripcion)
            VALUES (%s, %s, %s)
            RETURNING *
            """,
            (incidencia.tipo.value, incidencia.codigo_postal, incidencia.descripcion),
        ).fetchone()
    return fila


@app.get("/incidencias", response_model=list[Incidencia])
def listar_incidencias(
    codigo_postal: str | None = None,
    tipo: TipoServicio | None = None,
    limite: int = Query(default=50, ge=1, le=500),
):
    """Lista las incidencias mas recientes, con filtros opcionales por zona y tipo."""
    consulta = "SELECT * FROM incidencias WHERE 1=1"
    parametros = []
    if codigo_postal:
        consulta += " AND codigo_postal = %s"
        parametros.append(codigo_postal)
    if tipo:
        consulta += " AND tipo = %s"
        parametros.append(tipo.value)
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
