"""Configuracion comun de los tests.

Los tests usan una base de datos PostgreSQL real (en CI, un contenedor de servicio
de GitHub Actions). La URL se toma de la variable de entorno DATABASE_URL.
"""

import random

import pytest
from fastapi.testclient import TestClient

from main import app


@pytest.fixture(scope="session")
def client():
    # Usar TestClient como contexto ejecuta el arranque de la app (crea la tabla)
    with TestClient(app) as c:
        yield c


@pytest.fixture
def codigo_postal():
    """Un codigo postal distinto en cada test, para que no se mezclen sus datos."""
    return f"{random.randint(0, 99999):05d}"
