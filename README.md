# 📡 Spotter — detector de caídas masivas

[![CI](https://github.com/ccleren/spotter/actions/workflows/ci.yml/badge.svg)](https://github.com/ccleren/spotter/actions/workflows/ci.yml)
[![Terraform](https://img.shields.io/badge/Terraform-AWS-7B42BC?logo=terraform&logoColor=white)](infra/)
[![Amazon EKS](https://img.shields.io/badge/Amazon-EKS-FF9900?logo=kubernetes&logoColor=white)](k8s/)
[![Python](https://img.shields.io/badge/Python-3.12%20·%20FastAPI-3776AB?logo=python&logoColor=white)](app/)
[![Docker](https://img.shields.io/badge/Docker-Compose%20·%20ECR-2496ED?logo=docker&logoColor=white)](docker-compose.yml)
[![Prometheus](https://img.shields.io/badge/Prometheus-Alertmanager-E6522C?logo=prometheus&logoColor=white)](monitoring/)
[![Grafana](https://img.shields.io/badge/Grafana-dashboard-F46800?logo=grafana&logoColor=white)](monitoring/grafana/)
[![Amazon Bedrock](https://img.shields.io/badge/Amazon-Bedrock%20·%20Nova%20Micro-FF9900)](app/ia.py)

Detector de **caídas masivas** a partir de las incidencias de clientes de una operadora de telecomunicaciones. Cuando una zona acumula muchas incidencias del mismo servicio en pocos minutos (por ejemplo, 30 de fibra en el 28005 en 10 minutos), Spotter lo marca como **posible avería masiva**, lo muestra en un **panel web** y en **Grafana** y **avisa por correo**. Cada incidencia se clasifica con **IA (Amazon Bedrock)** por categoría y prioridad, y el equipo de soporte puede buscarlas, cerrarlas y reabrirlas con comentarios.

Todo corre en **Amazon EKS**, creado con **Terraform**, con imágenes en **ECR**, monitorización con **Prometheus y Grafana** e integración continua con **GitHub Actions**.

> Proyecto final del Bootcamp Cloud/DevOps. Nace de mi trabajo en soporte: en una avería masiva no llega un aviso único, sino decenas de incidencias sueltas que cada agente diagnostica por separado.

---

## 🎬 Demo

Capturas de un despliegue real en EKS (`eu-west-1`) durante una caída masiva simulada de fibra en el 28005.

![Panel de soporte con una posible caída masiva de fibra en el 28005](docs/capturas/panel.png)

| Dashboard de Grafana | Correo de Alertmanager (Amazon SES) |
|---|---|
| ![Dashboard de Grafana con una zona en caída masiva](docs/capturas/grafana.png) | ![Correo de alerta CaidaMasiva](docs/capturas/correo.png) |

<details>
<summary>Búsqueda de incidencias clasificadas por la IA</summary>

![Tabla de incidencias con categoría y prioridad asignadas por la IA](docs/capturas/incidencias.png)

</details>

---

## 📦 Qué incluye

- 🚨 **Detección de caídas masivas**: 15 o más incidencias del mismo servicio y zona en 10 minutos. Regla `CaidaMasiva` en Prometheus y endpoint `/masivas` con el recuento exacto.
- 🖥️ **Panel de soporte**: estado de la red, mapa de España por provincias (Leaflet), zonas afectadas, alta y búsqueda de incidencias con filtros, y cierre o reapertura siempre con comentario e historial. HTML, CSS y JavaScript sin frameworks.
- 🧠 **Clasificación con IA**: Amazon Nova Micro asigna categoría y prioridad en segundo plano. Si Bedrock falla, la detección sigue funcionando.
- 📊 **Monitorización**: dashboard de Grafana con la avería, el ranking de zonas, peticiones, latencia, CPU, memoria y una fila para la IA.
- 📧 **Alertas por correo**: Alertmanager avisa por Amazon SES al saltar y al resolverse la avería, y también si la API se cae (`ApiCaida`).
- ☁️ **Terraform en dos partes**: `infra/` (VPC, EKS, ECR, IAM; se crea y se destruye en cada sesión) e `infra/correo/` (SES, permanente y gratuita).
- 🔐 **Mínimo privilegio con EKS Pod Identity**: la API solo puede invocar el modelo de Bedrock y el driver EBS CSI tiene su propio rol. Ninguna clave en el repositorio.
- 🔁 **CI con GitHub Actions**: Ruff, 32 tests contra un PostgreSQL real, validación de Terraform y Kubernetes, y publicación de imágenes en GHCR.
- 🧪 **Simulador**: genera ruido de fondo y lanza averías, en local o como Job dentro del clúster.

---

## 🗺️ Arquitectura

```text
┌───────────────────────┐    ┌────────────────────────────────┐
│  GitHub Actions (CI)  │    │ Agente de soporte (panel web)  │
└───────────────────────┘    └────────────────────────────────┘
  tests e imágenes (GHCR)                     │ HTTP :80
┌─ AWS · eu-west-1 (creado con Terraform) ────┼────────────────────────────────────────────┐
│                                             ▼                                            │
│                            ┌────────────────────────────────┐   ┌────────────────────┐   │
│                            │         Load Balancer          │   │   Amazon Bedrock   │   │
│                            └────────────────────────────────┘   └────────────────────┘   │
│                                             │                              ▲             │
│ ┌─ Clúster EKS · 2 nodos t3.medium ─────────┼──────────────────────────────┼───────────┐ │
│ │                                           │               clasifica (IA) │           │ │
│ │ ┌─ namespace spotter ─────────────────────┼──────────────────────────────┼─────────┐ │ │
│ │ │                                         ▼     ┌────────────────────────┘         │ │ │
│ │ │  ┌────────────────────┐      ┌────────────────┴───┐      ┌────────────────────┐  │ │ │
│ │ │  │     Simulador      │─────►│  API + panel web   │─────►│     PostgreSQL     │  │ │ │
│ │ │  │  + Job de avería   │ POST │     2 réplicas     │ SQL  │    StatefulSet     │  │ │ │
│ │ │  └────────────────────┘      └────────────────────┘      └────────────────────┘  │ │ │
│ │ │                                         ▲                  ▲ disco EBS gp3 (CSI) │ │ │
│ │ └─────────────────────────────────────────┼────────────────────────────────────────┘ │ │
│ │                                           │ lee /metrics cada 15 s                   │ │
│ │ ┌─ namespace monitoring ──────────────────┼────────────────────────────────────────┐ │ │
│ │ │                                         │                                        │ │ │
│ │ │  ┌────────────────────┐      ┌────────────────────┐      ┌────────────────────┐  │ │ │
│ │ │  │      Grafana       │─────►│     Prometheus     │─────►│    Alertmanager    │  │ │ │
│ │ │  │ dashboard Spotter  │PromQL│  reglas de alerta  │alerta│   correo por SES   │  │ │ │
│ │ │  └────────────────────┘      └────────────────────┘      └────────────────────┘  │ │ │
│ │ │                                                                                  │ │ │
│ │ └──────────────────────────────────────────────────────────────────────────────────┘ │ │
│ │                                                                                      │ │
│ └─────────────────────▲────────────────────────────────────────────────────────────────┘ │
│                       │ imágenes                                                         │
│   ┌──────────────────────────────────────┐    ┌──────────────────────────────────────┐   │
│   │              Amazon ECR              │    │          IAM (Pod Identity)          │   │
│   │   spotter-api · spotter-simulador    │    │    rol API: Bedrock · rol EBS CSI    │   │
│   └──────────────────────────────────────┘    └──────────────────────────────────────┘   │
│                                                                                          │
└──────────────────────────────────────────────────────────────────────────────────────────┘
```

En local, `docker compose` levanta las mismas piezas (API, PostgreSQL, simulador, Prometheus, Alertmanager y Grafana) sin AWS.

### Cómo se detecta una caída masiva

1. Cada incidencia (`POST /incidencias`) se guarda en PostgreSQL y suma 1 a `spotter_incidencias_total{tipo, codigo_postal}`.
2. Prometheus lee la métrica cada 15 s y evalúa `CaidaMasiva`: 15 o más incidencias del mismo servicio y zona en 10 minutos.
3. Si se cumple durante 30 s, la alerta pasa a *firing*, Alertmanager envía el correo y Grafana marca la zona en rojo.
4. El panel consulta `/masivas`, que cuenta en la base de datos las incidencias **sin resolver**. Al resolver la avería, la franja vuelve a verde.

---

## 📡 API

| Método | Ruta | Descripción |
|---|---|---|
| `POST` | `/incidencias` | Registra una incidencia: servicio, código postal y descripción |
| `GET` | `/incidencias` | Busca por `codigo_postal`, `tipo`, `categoria`, `prioridad` y `estado`. Total en la cabecera `X-Total-Count` |
| `PATCH` | `/incidencias/{id}` | Cierra o reabre una incidencia, con comentario obligatorio |
| `GET` | `/incidencias/{id}/historial` | Cambios de estado con sus comentarios |
| `POST` | `/incidencias/cerrar` | Resuelve una avería: cierra las incidencias pendientes de una zona y servicio |
| `POST` | `/incidencias/clasificar-pendientes` | Manda a la IA las incidencias sin clasificar |
| `GET` | `/masivas` | Averías activas con su recuento |
| `GET` | `/` · `/docs` · `/health` · `/metrics` | Panel web, documentación, healthcheck y métricas |

**Clasificación con IA:** `categoria` (`sin_servicio`, `lentitud`, `cortes_intermitentes`, `equipo_cliente`, `llamadas`, `otros`) y `prioridad` (`alta`, `media`, `baja`), con el perfil de inferencia europeo `eu.amazon.nova-micro-v1:0`. El prompt (`app/ia.py`) incluye conocimiento del sector, como que la luz LOS en rojo significa que no llega señal de fibra.

**Ciclo de vida de una incidencia:** `abierta` → `cerrada` → `reabierta` → `cerrada`… Las reabiertas siguen contando como pendientes.

---

## 📁 Estructura

```
spotter/
├── app/                 API FastAPI, panel web (static/), IA, tests y Dockerfile
├── simulador/           Genera incidencias y simula caídas masivas
├── monitoring/          Prometheus, alertas, Alertmanager y dashboard de Grafana
├── infra/               Terraform del clúster (efímero): VPC, EKS, ECR, IAM
│   └── correo/          Terraform del correo de alertas (permanente): Amazon SES
├── k8s/                 Manifiestos de Kubernetes (kustomize)
│   ├── monitoring/      ServiceMonitor y reglas de alerta
│   └── demo/            Job que simula una caída masiva
├── .github/workflows/   CI con GitHub Actions
└── docker-compose.yml   Entorno local completo
```

---

## 🚀 Cómo levantarlo

### En local (Docker Compose)

Requisitos: Docker Desktop y, para la IA, la AWS CLI configurada. Sin AWS, pon `IA_ACTIVADA=false` en el `.env`.

```bash
cp .env.example .env              # PowerShell: copy .env.example .env  (y cambia las contraseñas)
docker compose up -d --build
docker compose run --rm simulador normal                            # ruido de fondo
docker compose run --rm simulador averia --cp 28005 --tipo fibra    # la avería (otra terminal)
docker compose down               # parar
```

Panel en http://localhost:8000 · API en http://localhost:8000/docs · Grafana en http://localhost:3000 · Prometheus en http://localhost:9090/alerts · Alertmanager en http://localhost:9093

### Avisos por correo (una sola vez)

```powershell
cd infra/correo
copy terraform.tfvars.example terraform.tfvars   # y pon tu correo dentro
terraform init
terraform apply                                  # después, pulsa el enlace del correo de verificación de AWS
terraform output -raw smtp_usuario
terraform output -raw smtp_password
```

Pon esos valores y tu correo en `ALERTAS_CORREO`, `SMTP_USUARIO` y `SMTP_PASSWORD` del `.env` (local) y en `monitoring/kube-prometheus-correo.yaml`, copiado del `.example` (EKS). Los dos archivos están excluidos de git. Sin ellos, todo funciona igual pero sin correos.

### En AWS (EKS)

Requisitos: AWS CLI, Terraform, kubectl, Helm y Docker. Comandos en PowerShell.

> El clúster cuesta unos **0,25 $/h** mientras existe. Destrúyelo al terminar.

```powershell
# 1. Infraestructura (unos 15 minutos)
cd infra; terraform init; terraform apply; cd ..
aws eks update-kubeconfig --region eu-west-1 --name spotter-eks

# 2. Imágenes en ECR
$ACCOUNT = aws sts get-caller-identity --query Account --output text
$ECR = "$ACCOUNT.dkr.ecr.eu-west-1.amazonaws.com"
aws ecr get-login-password --region eu-west-1 | docker login --username AWS --password-stdin $ECR
docker build -t "$ECR/spotter-api:2.0" ./app;             docker push "$ECR/spotter-api:2.0"
docker build -t "$ECR/spotter-simulador:2.0" ./simulador; docker push "$ECR/spotter-simulador:2.0"

# 3. Aplicación
kubectl create namespace spotter
kubectl create secret generic spotter-db -n spotter `
  --from-literal=POSTGRES_USER=spotter --from-literal=POSTGRES_PASSWORD=<contraseña> --from-literal=POSTGRES_DB=spotter
kubectl kustomize k8s | ForEach-Object { $_ -replace 'ACCOUNT_ID', $ACCOUNT } | kubectl apply -f -
kubectl get svc spotter-api -n spotter      # EXTERNAL-IP = dirección del panel

# 4. Monitorización
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm install monitoring prometheus-community/kube-prometheus-stack -n monitoring --create-namespace `
  -f monitoring/kube-prometheus-values.yaml -f monitoring/kube-prometheus-correo.yaml `
  --set grafana.adminPassword=<contraseña> --timeout 10m
kubectl create configmap spotter-dashboard -n monitoring --from-file=monitoring/grafana/dashboards/spotter.json
kubectl label configmap spotter-dashboard -n monitoring grafana_dashboard=1
kubectl apply -f k8s/monitoring/

# 5. Demo: lanzar una caída masiva
(Get-Content k8s/demo/averia-job.yaml) -replace 'ACCOUNT_ID', $ACCOUNT | kubectl create -f -
```

Grafana y Prometheus, cada uno en su terminal:

```powershell
kubectl port-forward svc/monitoring-grafana 3000:80 -n monitoring
kubectl port-forward svc/monitoring-kube-prometheus-prometheus 9090 -n monitoring
```

### Destruir

Primero lo que crea Kubernetes en AWS (el Load Balancer y el disco de PostgreSQL); si no, quedan recursos cobrando y Terraform no puede borrar la VPC.

```powershell
helm uninstall monitoring -n monitoring
kubectl delete namespace spotter monitoring
cd infra; terraform destroy               # dentro de infra/, nunca en infra/correo

# Ambos deben devolver []
aws elb describe-load-balancers --region eu-west-1 --query "LoadBalancerDescriptions[].DNSName"
aws ec2 describe-volumes --region eu-west-1 --filters Name=status,Values=available --query "Volumes[].VolumeId"
```

---

## 🧪 Tests e integración continua

```bash
docker compose run --rm -v "${PWD}/app:/app" api sh -c "pip install -q -r requirements-dev.txt && pytest -v"
```

| Job de GitHub Actions | Qué hace |
|---|---|
| Tests y lint | Ruff + 32 tests con pytest contra un PostgreSQL de servicio |
| Validar Terraform y Kubernetes | `terraform fmt -check`, `terraform validate` y `kubectl kustomize k8s` |
| Imágenes | En `main`, construye y publica las imágenes en GHCR |

---

## 💰 Coste

El entorno de AWS se crea al empezar y se destruye al terminar, así que solo se pagan las horas de uso (on-demand, eu-west-1, sin IVA):

| Recurso | Configuración | Coste por hora |
|---|---|---|
| Control plane de EKS | 1 clúster | 0,100 $ |
| Nodos EC2 | 2 × t3.medium | 0,091 $ |
| Load Balancer | 1 | ~0,040 $ |
| IPv4 públicas y discos EBS | — | ~0,015 $ |
| **Total** | | **~0,25 $** |

ECR, Bedrock (una fracción de céntimo por incidencia), SES y GitHub Actions cuestan céntimos o nada. Para mantener el coste bajo: desarrollo en local, subredes públicas sin NAT Gateway, PostgreSQL en el clúster en vez de RDS y una alerta de AWS Budgets.

---

## ⚠️ Límites conocidos

Decisiones tomadas a propósito para una demo, y lo que cambiaría en producción:

- **Sin autenticación ni HTTPS** en el panel: irían detrás de un login (Amazon Cognito) y con certificado en el Load Balancer.
- **Subredes públicas** para no pagar un NAT Gateway: en producción, nodos en subredes privadas.
- **PostgreSQL con una réplica y sin copias:** en producción, RDS Multi-AZ con backups.
- **Estado de Terraform en local:** con más personas, backend remoto en S3 con bloqueo.
- **Despliegue en EKS manual y sin autoescalado:** siguientes pasos, despliegue continuo desde GitHub Actions y un HorizontalPodAutoscaler.
- **Dos formas de contar:** Prometheus mide las incidencias que *entraron* en 10 minutos y `/masivas` las que siguen *sin resolver*. Al resolver la avería, el panel vuelve a verde enseguida y la alerta de Prometheus tarda hasta 10 minutos en resolverse.
- **Correo desde Gmail a través de SES:** puede llegar a spam. En producción, dominio propio con DKIM y SES fuera del modo sandbox.
