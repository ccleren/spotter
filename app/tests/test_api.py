"""Tests de la API de Spotter."""

UMBRAL = 15  # el mismo valor por defecto que usa la API


def crear(client, codigo_postal, tipo="fibra", descripcion="Sin internet"):
    return client.post(
        "/incidencias",
        json={"tipo": tipo, "codigo_postal": codigo_postal, "descripcion": descripcion},
    )


def zonas_masivas(client):
    datos = client.get("/masivas").json()
    return {(m["codigo_postal"], m["tipo"]): m["incidencias"] for m in datos["masivas"]}


# --- Salud ---

def test_health(client):
    respuesta = client.get("/health")
    assert respuesta.status_code == 200
    assert respuesta.json() == {"status": "ok"}


# --- Crear incidencias ---

def test_crear_incidencia(client, codigo_postal):
    respuesta = crear(client, codigo_postal)
    assert respuesta.status_code == 201
    incidencia = respuesta.json()
    assert incidencia["codigo_postal"] == codigo_postal
    assert incidencia["tipo"] == "fibra"
    assert incidencia["estado"] == "abierta"
    assert "id" in incidencia and "creada_en" in incidencia


def test_rechaza_codigo_postal_invalido(client):
    assert crear(client, "123").status_code == 422


def test_rechaza_tipo_desconocido(client, codigo_postal):
    assert crear(client, codigo_postal, tipo="satelite").status_code == 422


def test_rechaza_descripcion_vacia(client, codigo_postal):
    assert crear(client, codigo_postal, descripcion="").status_code == 422


# --- Listar ---

def test_listar_filtra_por_zona_y_tipo(client, codigo_postal):
    crear(client, codigo_postal, tipo="fibra")
    crear(client, codigo_postal, tipo="movil")

    respuesta = client.get("/incidencias", params={"codigo_postal": codigo_postal, "tipo": "movil"})
    assert respuesta.status_code == 200
    incidencias = respuesta.json()
    assert len(incidencias) == 1
    assert incidencias[0]["tipo"] == "movil"


# --- Deteccion de caidas masivas (el nucleo del proyecto) ---

def test_detecta_caida_masiva_al_llegar_al_umbral(client, codigo_postal):
    for _ in range(UMBRAL):
        crear(client, codigo_postal, tipo="fibra")

    masivas = zonas_masivas(client)
    assert masivas.get((codigo_postal, "fibra")) == UMBRAL


def test_no_detecta_caida_por_debajo_del_umbral(client, codigo_postal):
    for _ in range(UMBRAL - 1):
        crear(client, codigo_postal, tipo="tv")

    assert (codigo_postal, "tv") not in zonas_masivas(client)


def test_no_mezcla_servicios_distintos(client, codigo_postal):
    # 10 de fibra + 10 de movil en la misma zona: ninguno llega a 15 por separado
    for _ in range(10):
        crear(client, codigo_postal, tipo="fibra")
        crear(client, codigo_postal, tipo="movil")

    masivas = zonas_masivas(client)
    assert (codigo_postal, "fibra") not in masivas
    assert (codigo_postal, "movil") not in masivas


# --- Metricas ---

def test_metricas_cuentan_incidencias(client, codigo_postal):
    crear(client, codigo_postal, tipo="fijo")

    metricas = client.get("/metrics").text
    linea = [
        fila for fila in metricas.splitlines()
        if fila.startswith("spotter_incidencias_total{")
        and f'codigo_postal="{codigo_postal}"' in fila
        and 'tipo="fijo"' in fila
    ]
    assert len(linea) == 1
    assert linea[0].endswith(" 1.0")


# --- Panel web ---

def test_panel_web_se_sirve_en_la_raiz(client):
    respuesta = client.get("/")
    assert respuesta.status_code == 200
    assert "text/html" in respuesta.headers["content-type"]
    assert "Spotter" in respuesta.text


def test_la_api_sigue_respondiendo_con_el_panel_montado(client):
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/docs").status_code == 200
