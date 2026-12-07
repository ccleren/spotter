# Spotter

Detector de caídas masivas a partir de incidencias de clientes de una operadora de telecomunicaciones.
Proyecto final del Bootcamp Cloud/DevOps: FastAPI + PostgreSQL, Docker, Terraform, Amazon EKS, Prometheus y Grafana.

> En construcción.

## Estructura

```
spotter/
├── app/            API FastAPI (código y Dockerfile)
├── simulador/      Script que genera incidencias y simula caídas masivas
├── monitoring/     Configuración de Prometheus, reglas de alerta y dashboards de Grafana
├── infra/          Terraform: VPC, EKS, ECR, IAM
├── k8s/            Manifiestos de Kubernetes
└── docker-compose.yml   Entorno local completo
```

## Ejecución en local

Requisitos: Docker Desktop.

```bash
cp .env.example .env        # en Windows PowerShell: copy .env.example .env
docker compose up --build
```

Comprobar que la API responde:

- http://localhost:8000/health
- http://localhost:8000/docs (documentación interactiva)
