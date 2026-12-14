"""Conexion con PostgreSQL y creacion de la tabla de incidencias."""

import os

import psycopg
from psycopg.rows import dict_row

DATABASE_URL = os.environ["DATABASE_URL"]


def get_conn():
    """Abre una conexion nueva. Cada fila se devuelve como diccionario."""
    return psycopg.connect(DATABASE_URL, row_factory=dict_row)


def init_db():
    """Crea la tabla y el indice si todavia no existen."""
    with get_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS incidencias (
                id            SERIAL PRIMARY KEY,
                tipo          TEXT        NOT NULL,
                codigo_postal CHAR(5)     NOT NULL,
                descripcion   TEXT        NOT NULL,
                estado        TEXT        NOT NULL DEFAULT 'abierta',
                creada_en     TIMESTAMPTZ NOT NULL DEFAULT now()
            )
            """
        )
        # Columnas de la clasificacion con IA (se anaden si la tabla ya existia)
        conn.execute("ALTER TABLE incidencias ADD COLUMN IF NOT EXISTS categoria TEXT")
        conn.execute("ALTER TABLE incidencias ADD COLUMN IF NOT EXISTS prioridad TEXT")
        # Acelera la consulta de /masivas, que filtra por fecha y agrupa por zona y tipo
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_incidencias_zona_tipo_fecha
            ON incidencias (codigo_postal, tipo, creada_en)
            """
        )
