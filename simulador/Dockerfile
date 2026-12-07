FROM python:3.12-slim

WORKDIR /simulador
COPY simulador.py .

# Sin buffer, para ver cada incidencia en cuanto se envia
ENV PYTHONUNBUFFERED=1

ENTRYPOINT ["python", "simulador.py"]
