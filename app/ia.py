"""Clasificacion de incidencias con IA (Amazon Bedrock).

A partir del texto que escribe el cliente, un modelo de lenguaje (Amazon Nova Micro)
asigna una categoria y una prioridad a la incidencia. Se ejecuta en segundo plano:
si Bedrock falla, la incidencia simplemente se queda sin clasificar.
"""

import json
import logging
import os

import boto3
from botocore.config import Config
from prometheus_client import Counter, Histogram

IA_ACTIVADA = os.getenv("IA_ACTIVADA", "false").lower() == "true"
MODELO = os.getenv("BEDROCK_MODEL_ID", "eu.amazon.nova-micro-v1:0")
REGION = os.getenv("AWS_REGION", "eu-west-1")

CATEGORIAS = ["sin_servicio", "lentitud", "cortes_intermitentes", "equipo_cliente", "llamadas", "otros"]
PRIORIDADES = ["alta", "media", "baja"]

PROMPT = """Eres el sistema de triaje de incidencias de una operadora de telecomunicaciones.
Clasifica la incidencia del cliente y responde UNICAMENTE con un objeto JSON con dos campos:
- "categoria": una de estas opciones: {categorias}
- "prioridad": "alta" si el cliente se ha quedado sin servicio, "media" si el servicio funciona mal o a ratos, "baja" en cualquier otro caso.

Conocimiento del sector que debes aplicar:
- La luz LOS en rojo o parpadeando en el router o la ONT significa que no llega senal de fibra desde la red (fibra cortada, averia en la central). Es "sin_servicio" con prioridad "alta", NO un problema del equipo del cliente.
- Usa "equipo_cliente" solo cuando el servicio llega pero falla el aparato del cliente (decodificador, router o telefono averiado).

Servicio afectado: {tipo}
Texto del cliente: {descripcion}"""

CLASIFICACIONES = Counter(
    "spotter_ia_clasificaciones_total",
    "Clasificaciones de incidencias con IA, por resultado (ok o error)",
    ["resultado"],
)
LATENCIA = Histogram("spotter_ia_latencia_segundos", "Tiempo de respuesta de Bedrock al clasificar")

log = logging.getLogger("spotter.ia")
_cliente = None


def _bedrock():
    """Cliente de Bedrock, creado una sola vez. Las credenciales las pone el entorno."""
    global _cliente
    if _cliente is None:
        _cliente = boto3.client(
            "bedrock-runtime",
            region_name=REGION,
            config=Config(connect_timeout=5, read_timeout=15, retries={"max_attempts": 2}),
        )
    return _cliente


def interpretar_respuesta(texto):
    """Extrae categoria y prioridad del texto del modelo y las valida.

    El modelo a veces envuelve el JSON en ```json ... ```: se toma lo que hay entre
    la primera llave y la ultima. Valores desconocidos se sustituyen por otros/media.
    """
    inicio, fin = texto.find("{"), texto.rfind("}")
    if inicio == -1 or fin == -1:
        raise ValueError(f"La respuesta no contiene JSON: {texto!r}")
    datos = json.loads(texto[inicio : fin + 1])

    categoria = str(datos.get("categoria", "")).strip().lower()
    prioridad = str(datos.get("prioridad", "")).strip().lower()
    return {
        "categoria": categoria if categoria in CATEGORIAS else "otros",
        "prioridad": prioridad if prioridad in PRIORIDADES else "media",
    }


def clasificar(tipo, descripcion):
    """Devuelve {"categoria", "prioridad"} o None si la IA esta desactivada o falla."""
    if not IA_ACTIVADA:
        return None
    try:
        with LATENCIA.time():
            respuesta = _bedrock().converse(
                modelId=MODELO,
                messages=[{
                    "role": "user",
                    "content": [{"text": PROMPT.format(
                        categorias=", ".join(CATEGORIAS), tipo=tipo, descripcion=descripcion
                    )}],
                }],
                inferenceConfig={"maxTokens": 100, "temperature": 0},
            )
        resultado = interpretar_respuesta(respuesta["output"]["message"]["content"][0]["text"])
        CLASIFICACIONES.labels(resultado="ok").inc()
        return resultado
    except Exception:  # cualquier fallo de red, permisos o formato: no se rompe nada
        log.exception("No se pudo clasificar la incidencia con Bedrock")
        CLASIFICACIONES.labels(resultado="error").inc()
        return None
