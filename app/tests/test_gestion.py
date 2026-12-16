"""Tests de la gestion de incidencias (cerrar, reabrir, historial) y de la busqueda con filtros."""

from tests.test_api import UMBRAL, crear, zonas_masivas


def cambiar(client, id_incidencia, estado, comentario="Revisado por soporte"):
    return client.patch(f"/incidencias/{id_incidencia}", json={"estado": estado, "comentario": comentario})


def test_cerrar_y_reabrir_guarda_el_historial(client, codigo_postal):
    incidencia = crear(client, codigo_postal).json()

    cerrada = cambiar(client, incidencia["id"], "cerrada", "Router reiniciado, el cliente ya navega")
    assert cerrada.status_code == 200
    assert cerrada.json()["estado"] == "cerrada"
    assert cerrada.json()["cerrada_en"] is not None
    assert cerrada.json()["ultimo_comentario"] == "Router reiniciado, el cliente ya navega"

    reabierta = cambiar(client, incidencia["id"], "reabierta", "El cliente vuelve a llamar")
    assert reabierta.json()["estado"] == "reabierta"
    assert reabierta.json()["cerrada_en"] is None

    historial = client.get(f"/incidencias/{incidencia['id']}/historial").json()
    assert [(h["estado"], h["comentario"]) for h in historial] == [
        ("cerrada", "Router reiniciado, el cliente ya navega"),
        ("reabierta", "El cliente vuelve a llamar"),
    ]


def test_no_se_reabre_lo_que_no_esta_cerrado(client, codigo_postal):
    incidencia = crear(client, codigo_postal).json()
    assert cambiar(client, incidencia["id"], "reabierta").status_code == 409


def test_no_se_cierra_dos_veces(client, codigo_postal):
    incidencia = crear(client, codigo_postal).json()
    assert cambiar(client, incidencia["id"], "cerrada").status_code == 200
    assert cambiar(client, incidencia["id"], "cerrada").status_code == 409


def test_una_reabierta_cuenta_para_la_caida_masiva(client, codigo_postal):
    creadas = [crear(client, codigo_postal, tipo="fibra").json() for _ in range(UMBRAL)]
    cambiar(client, creadas[0]["id"], "cerrada")
    assert (codigo_postal, "fibra") not in zonas_masivas(client)  # 14 pendientes

    cambiar(client, creadas[0]["id"], "reabierta")
    assert zonas_masivas(client).get((codigo_postal, "fibra")) == UMBRAL  # vuelve a haber 15


def test_cerrar_sin_comentario_se_rechaza(client, codigo_postal):
    incidencia = crear(client, codigo_postal).json()
    respuesta = client.patch(f"/incidencias/{incidencia['id']}", json={"estado": "cerrada"})
    assert respuesta.status_code == 422


def test_cerrar_incidencia_inexistente_da_404(client):
    assert cambiar(client, 999999999, "cerrada").status_code == 404
    assert client.get("/incidencias/999999999/historial").status_code == 404


def test_estado_desconocido_se_rechaza(client, codigo_postal):
    incidencia = crear(client, codigo_postal).json()
    assert cambiar(client, incidencia["id"], "archivada").status_code == 422
    assert cambiar(client, incidencia["id"], "abierta").status_code == 422  # solo se cierra o se reabre


def test_cerrar_en_bloque_resuelve_la_caida_masiva(client, codigo_postal):
    for _ in range(UMBRAL):
        crear(client, codigo_postal, tipo="fibra")
    crear(client, codigo_postal, tipo="movil")  # otro servicio: no debe cerrarse
    assert (codigo_postal, "fibra") in zonas_masivas(client)

    respuesta = client.post(
        "/incidencias/cerrar",
        json={"codigo_postal": codigo_postal, "tipo": "fibra", "comentario": "Fibra cortada reparada"},
    )
    assert respuesta.json()["cerradas"] == UMBRAL

    # La averia deja de estar activa y la incidencia de movil sigue abierta
    assert (codigo_postal, "fibra") not in zonas_masivas(client)
    pendientes = client.get(
        "/incidencias", params={"codigo_postal": codigo_postal, "estado": ["abierta", "reabierta"]}
    ).json()
    assert [i["tipo"] for i in pendientes] == ["movil"]

    # Cada incidencia cerrada guarda el comentario en su historial
    cerrada = client.get("/incidencias", params={"codigo_postal": codigo_postal, "estado": "cerrada"}).json()[0]
    assert cerrada["ultimo_comentario"] == "Fibra cortada reparada"
    assert client.get(f"/incidencias/{cerrada['id']}/historial").json()[0]["comentario"] == "Fibra cortada reparada"


def test_busqueda_combina_filtros_y_devuelve_el_total(client, codigo_postal):
    for _ in range(3):
        crear(client, codigo_postal, tipo="tv")
    crear(client, codigo_postal, tipo="fijo")

    respuesta = client.get("/incidencias", params={"codigo_postal": codigo_postal, "tipo": "tv", "limite": 2})
    assert respuesta.headers["X-Total-Count"] == "3"  # hay 3 en total...
    assert len(respuesta.json()) == 2                   # ...aunque solo se devuelvan 2


def test_busqueda_por_estado(client, codigo_postal):
    primera = crear(client, codigo_postal).json()
    crear(client, codigo_postal)
    cambiar(client, primera["id"], "cerrada")

    cerradas = client.get("/incidencias", params={"codigo_postal": codigo_postal, "estado": "cerrada"})
    assert cerradas.headers["X-Total-Count"] == "1"
    assert cerradas.json()[0]["id"] == primera["id"]


def test_busqueda_por_varios_estados(client, codigo_postal):
    a, b, c = (crear(client, codigo_postal).json() for _ in range(3))
    cambiar(client, a["id"], "cerrada")
    cambiar(client, b["id"], "cerrada")
    cambiar(client, b["id"], "reabierta")

    pendientes = client.get(
        "/incidencias", params={"codigo_postal": codigo_postal, "estado": ["abierta", "reabierta"]}
    )
    assert pendientes.headers["X-Total-Count"] == "2"
    assert {i["id"] for i in pendientes.json()} == {b["id"], c["id"]}
