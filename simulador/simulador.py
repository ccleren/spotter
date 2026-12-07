"""Simulador de incidencias para Spotter.

Dos modos:
  normal  -> goteo constante de incidencias aleatorias, repartidas por zonas y servicios
  averia  -> rafaga de incidencias del mismo tipo en una misma zona (caida masiva)

Ejemplos:
  python simulador.py normal
  python simulador.py averia --cp 28005 --tipo fibra --cantidad 30

Solo usa la libreria estandar de Python: no hace falta instalar nada.
"""

import argparse
import json
import os
import random
import time
import urllib.error
import urllib.request

API_URL = os.getenv("API_URL", "http://localhost:8000")

CODIGOS_POSTALES = [
    "28001", "28005", "28012", "28015", "28020", "28028",
    "28039", "28045", "08001", "08015", "18001", "41001",
]

DESCRIPCIONES = {
    "fibra": [
        "Sin internet desde esta mañana",
        "El router tiene la luz LOS en rojo",
        "La conexión va muy lenta",
        "Se corta internet cada pocos minutos",
        "No tengo conexión ni por cable ni por wifi",
    ],
    "movil": [
        "No tengo cobertura en casa",
        "No puedo hacer llamadas",
        "Los datos móviles no funcionan",
        "Las llamadas se cortan",
    ],
    "fijo": [
        "El teléfono fijo no da tono",
        "No puedo recibir llamadas en el fijo",
        "Se oye ruido en la línea",
    ],
    "tv": [
        "La televisión no carga los canales",
        "El decodificador muestra un error",
        "La imagen se congela continuamente",
    ],
}


def enviar_incidencia(tipo, codigo_postal):
    """Envia una incidencia a la API y muestra el resultado por pantalla."""
    datos = {
        "tipo": tipo,
        "codigo_postal": codigo_postal,
        "descripcion": random.choice(DESCRIPCIONES[tipo]),
    }
    peticion = urllib.request.Request(
        f"{API_URL}/incidencias",
        data=json.dumps(datos).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(peticion, timeout=5) as respuesta:
            print(f"[{respuesta.status}] {tipo:<5} {codigo_postal}  {datos['descripcion']}")
    except urllib.error.URLError as error:
        print(f"[ERROR] No se pudo enviar la incidencia: {error}")


def modo_normal(intervalo, duracion):
    """Ruido de fondo: una incidencia aleatoria cada 'intervalo' segundos."""
    print(f"Modo normal: una incidencia cada {intervalo}s contra {API_URL} (Ctrl+C para parar)")
    inicio = time.time()
    while duracion == 0 or time.time() - inicio < duracion:
        enviar_incidencia(random.choice(list(DESCRIPCIONES)), random.choice(CODIGOS_POSTALES))
        time.sleep(intervalo)


def modo_averia(codigo_postal, tipo, cantidad, pausa):
    """Caida masiva: muchas incidencias del mismo tipo en la misma zona."""
    print(f"Modo avería: {cantidad} incidencias de {tipo} en {codigo_postal} contra {API_URL}")
    for _ in range(cantidad):
        enviar_incidencia(tipo, codigo_postal)
        time.sleep(pausa)
    print("Avería simulada. Consulta /masivas para ver si se ha detectado.")


def main():
    parser = argparse.ArgumentParser(description="Simulador de incidencias para Spotter")
    modos = parser.add_subparsers(dest="modo", required=True)

    normal = modos.add_parser("normal", help="Goteo de incidencias aleatorias")
    normal.add_argument("--intervalo", type=float, default=3, help="Segundos entre incidencias (por defecto 3)")
    normal.add_argument("--duracion", type=int, default=0, help="Segundos que dura; 0 = hasta Ctrl+C")

    averia = modos.add_parser("averia", help="Simula una caída masiva en una zona")
    averia.add_argument("--cp", default="28005", help="Código postal afectado (por defecto 28005)")
    averia.add_argument("--tipo", default="fibra", choices=list(DESCRIPCIONES), help="Servicio afectado")
    averia.add_argument("--cantidad", type=int, default=30, help="Número de incidencias (por defecto 30)")
    averia.add_argument("--pausa", type=float, default=0.3, help="Segundos entre incidencias (por defecto 0.3)")

    args = parser.parse_args()
    try:
        if args.modo == "normal":
            modo_normal(args.intervalo, args.duracion)
        else:
            modo_averia(args.cp, args.tipo, args.cantidad, args.pausa)
    except KeyboardInterrupt:
        print("\nSimulador detenido.")


if __name__ == "__main__":
    main()
