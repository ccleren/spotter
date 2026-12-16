"""Tests de la clasificacion con IA. No llaman a Bedrock: se simula su respuesta."""

import pytest

import ia

# --- Interpretar la respuesta del modelo ---

def test_interpreta_json_correcto():
    texto = '{"categoria": "sin_servicio", "prioridad": "alta"}'
    assert ia.interpretar_respuesta(texto) == {"categoria": "sin_servicio", "prioridad": "alta"}


def test_interpreta_json_envuelto_en_markdown():
    texto = 'Claro:\n```json\n{"categoria": "lentitud", "prioridad": "media"}\n```'
    assert ia.interpretar_respuesta(texto) == {"categoria": "lentitud", "prioridad": "media"}


def test_valores_desconocidos_se_normalizan():
    texto = '{"categoria": "extraterrestres", "prioridad": "urgentisima"}'
    assert ia.interpretar_respuesta(texto) == {"categoria": "otros", "prioridad": "media"}


def test_respuesta_sin_json_da_error():
    with pytest.raises(ValueError):
        ia.interpretar_respuesta("No sabría decirte")


def test_ia_desactivada_no_clasifica(monkeypatch):
    monkeypatch.setattr(ia, "IA_ACTIVADA", False)
    assert ia.clasificar("fibra", "Sin internet") is None


# --- Integracion con la API ---

def test_api_guarda_la_clasificacion(client, codigo_postal, monkeypatch):
    monkeypatch.setattr(ia, "IA_ACTIVADA", True)
    monkeypatch.setattr(ia, "clasificar", lambda tipo, descripcion: {"categoria": "sin_servicio", "prioridad": "alta"})

    creada = client.post(
        "/incidencias",
        json={"tipo": "fibra", "codigo_postal": codigo_postal, "descripcion": "Sin internet desde ayer"},
    )
    assert creada.status_code == 201

    # La clasificacion se hace en segundo plano; el TestClient espera a que termine
    incidencias = client.get("/incidencias", params={"codigo_postal": codigo_postal}).json()
    assert incidencias[0]["categoria"] == "sin_servicio"
    assert incidencias[0]["prioridad"] == "alta"


def test_api_funciona_aunque_la_ia_falle(client, codigo_postal, monkeypatch):
    monkeypatch.setattr(ia, "IA_ACTIVADA", True)
    monkeypatch.setattr(ia, "clasificar", lambda tipo, descripcion: None)  # como si Bedrock fallase

    creada = client.post(
        "/incidencias",
        json={"tipo": "movil", "codigo_postal": codigo_postal, "descripcion": "No tengo cobertura"},
    )
    assert creada.status_code == 201
    incidencias = client.get("/incidencias", params={"codigo_postal": codigo_postal}).json()
    assert incidencias[0]["categoria"] is None


def test_clasificar_pendientes(client, codigo_postal, monkeypatch):
    # Incidencia creada con la IA desactivada: se queda sin clasificar
    creada = client.post(
        "/incidencias",
        json={"tipo": "tv", "codigo_postal": codigo_postal, "descripcion": "El decodificador no arranca"},
    ).json()
    assert creada["categoria"] is None

    monkeypatch.setattr(ia, "IA_ACTIVADA", True)
    monkeypatch.setattr(ia, "clasificar", lambda tipo, descripcion: {"categoria": "equipo_cliente", "prioridad": "media"})
    respuesta = client.post("/incidencias/clasificar-pendientes")
    assert respuesta.status_code == 200
    assert respuesta.json()["en_cola"] >= 1

    incidencia = client.get("/incidencias", params={"codigo_postal": codigo_postal}).json()[0]
    assert incidencia["categoria"] == "equipo_cliente"


def test_clasificar_pendientes_con_ia_desactivada_da_409(client):
    assert client.post("/incidencias/clasificar-pendientes").status_code == 409
