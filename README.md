# Spotter

[![CI](https://github.com/ccleren/spotter/actions/workflows/ci.yml/badge.svg)](https://github.com/ccleren/spotter/actions/workflows/ci.yml)

Detector de caídas masivas a partir de incidencias de clientes de una operadora de telecomunicaciones.

Cuando una zona acumula muchas incidencias del mismo servicio en pocos minutos (por ejemplo, 30 incidencias de fibra en el 28005 en 10 minutos), Spotter lo detecta como una posible avería masiva, lo muestra en Grafana y lanza una alerta automáticamente.

Proyecto final del Bootcamp Cloud/DevOps: FastAPI + PostgreSQL, Docker, Terraform, Amazon EKS, Prometheus y Grafana.

> En construcción.

## Arquitectura

```text
                             ┌────────────────────────────────┐
                             │ Agente de soporte / navegador  │
                             └────────────────────────────────┘
                                              │ POST /incidencias · HTTP :80
┌─ AWS · eu-west-1 (creado con Terraform) ────┼────────────────────────────────────────────┐
│                                             ▼                                            │
│                            ┌────────────────────────────────┐                            │
│                            │         Load Balancer          │                            │
│                            └────────────────────────────────┘                            │
│                                             │                                            │
│ ┌─ Clúster EKS · 2 nodos t3.medium ─────────┼──────────────────────────────────────────┐ │
│ │                                           │                                          │ │
│ │ ┌─ namespace spotter ─────────────────────┼────────────────────────────────────────┐ │ │
│ │ │                                         ▼                                        │ │ │
│ │ │  ┌────────────────────┐      ┌────────────────────┐      ┌────────────────────┐  │ │ │
│ │ │  │     Simulador      │─────►│    API FastAPI     │─────►│     PostgreSQL     │  │ │ │
│ │ │  │  + Job de avería   │ POST │     2 réplicas     │ SQL  │    StatefulSet     │  │ │ │
│ │ │  └────────────────────┘      └────────────────────┘      └────────────────────┘  │ │ │
│ │ │                                         ▲                  ▲ disco EBS gp3 (CSI) │ │ │
│ │ └─────────────────────────────────────────┼────────────────────────────────────────┘ │ │
│ │                                           │ lee /metrics cada 15 s                   │ │
│ │ ┌─ namespace monitoring ──────────────────┼────────────────────────────────────────┐ │ │
│ │ │                                         │                                        │ │ │
│ │ │  ┌────────────────────┐      ┌────────────────────┐      ┌────────────────────┐  │ │ │
│ │ │  │      Grafana       │─────►│     Prometheus     │─────►│    Alertmanager    │  │ │ │
│ │ │  │ dashboard Spotter  │PromQL│  reglas de alerta  │alerta│       avisos       │  │ │ │
│ │ │  └────────────────────┘      └────────────────────┘      └────────────────────┘  │ │ │
│ │ │                                                                                  │ │ │
│ │ └──────────────────────────────────────────────────────────────────────────────────┘ │ │
│ │                                                                                      │ │
│ └─────────────────────▲────────────────────────────────────────────────────────────────┘ │
│                       │ imágenes                                                         │
│   ┌──────────────────────────────────────┐    ┌──────────────────────────────────────┐   │
│   │              Amazon ECR              │    │                 IAM                  │   │
│   │   spotter-api · spotter-simulador    │    │     roles EKS · nodos · EBS CSI      │   │
│   └──────────────────────────────────────┘    └──────────────────────────────────────┘   │
│                                                                                          │
└──────────────────────────────────────────────────────────────────────────────────────────┘
```

En local, `docker compose` levanta las mismas piezas (API, PostgreSQL, simulador, Prometheus, Alertmanager y Grafana) en una sola máquina, sin AWS.

**Cómo se detecta una caída masiva**

1. Las incidencias llegan a la API (`POST /incidencias`) y se guardan en PostgreSQL.
2. Cada incidencia suma 1 a la métrica `spotter_incidencias_total{tipo, codigo_postal}`.
3. Prometheus lee esa métrica cada 15 segundos y evalúa la regla `CaidaMasiva`: 15 o más incidencias del mismo servicio en la misma zona en los últimos 10 minutos.
4. Si se cumple durante 30 segundos, la alerta pasa a *firing*, Alertmanager la recibe y Grafana marca la zona en rojo.
5. `GET /masivas` da la misma información con el recuento exacto, consultando directamente la base de datos.

## Estructura

```
spotter/
├── app/                 API FastAPI (código, tests y Dockerfile)
├── simulador/           Script que genera incidencias y simula caídas masivas
├── monitoring/          Prometheus, alertas, Alertmanager y dashboard de Grafana
├── .github/workflows/   Pipeline de CI (GitHub Actions)
├── infra/               Terraform: VPC, EKS, ECR, IAM
├── k8s/                 Manifiestos de Kubernetes
│   ├── monitoring/      ServiceMonitor y reglas de alerta para Prometheus en EKS
│   └── demo/            Job que simula una caída masiva dentro del clúster
└── docker-compose.yml   Entorno local completo
```

## API

| Método | Ruta | Descripción |
|---|---|---|
| `POST` | `/incidencias` | Registra una incidencia: tipo de servicio, código postal y descripción |
| `GET` | `/incidencias` | Busca incidencias por `codigo_postal`, `tipo`, `categoria`, `prioridad` y `estado` (admite varios). La cabecera `X-Total-Count` da el total |
| `PATCH` | `/incidencias/{id}` | Cierra o reabre una incidencia, con un comentario obligatorio |
| `GET` | `/incidencias/{id}/historial` | Cambios de estado de una incidencia con sus comentarios |
| `POST` | `/incidencias/cerrar` | Resuelve una avería: cierra todas las incidencias pendientes de una zona y servicio |
| `POST` | `/incidencias/clasificar-pendientes` | Manda a la IA, en segundo plano, las incidencias que se quedaron sin clasificar |
| `GET` | `/masivas` | Averías activas: zonas con 15 o más incidencias sin resolver del mismo servicio en los últimos 10 minutos |
| `GET` | `/` | Panel web de soporte (ver abajo) |
| `GET` | `/health` | Healthcheck |
| `GET` | `/metrics` | Métricas para Prometheus |

## Clasificación con IA (Amazon Bedrock)

Cada incidencia nueva se clasifica automáticamente con **Amazon Nova Micro** (perfil de inferencia europeo `eu.amazon.nova-micro-v1:0`), a partir del texto que escribe el cliente:

| Campo | Valores |
|---|---|
| `categoria` | `sin_servicio`, `lentitud`, `cortes_intermitentes`, `equipo_cliente`, `llamadas`, `otros` |
| `prioridad` | `alta` (sin servicio), `media` (funciona mal o a ratos), `baja` (resto) |

- **En segundo plano:** la API guarda la incidencia y responde al momento; la clasificación llega uno o dos segundos después. Así una avalancha de incidencias no se frena esperando a la IA.
- **Tolerante a fallos:** si Bedrock no responde, la incidencia se queda sin clasificar (`null`) y la detección de caídas masivas sigue funcionando igual, porque no depende de la IA.
- **Permisos mínimos:** en EKS, la API usa un rol de IAM propio (EKS Pod Identity) que solo permite invocar este modelo.
- **Observable:** métricas `spotter_incidencias_clasificadas_total`, `spotter_ia_clasificaciones_total` y `spotter_ia_latencia_segundos`, con su propia fila en el dashboard de Grafana.

## Panel web de soporte

La propia API sirve un panel en la raíz (`http://localhost:8000` en local, o la dirección del Load Balancer en EKS), hecho con HTML, CSS y JavaScript sin frameworks (`app/static/`). Se actualiza solo cada 5 segundos:

- **Estado de la red:** una franja verde ("Red estable") que pasa a roja con la zona y el servicio afectados cuando hay una posible caída masiva.
- **Mapa de España** (Leaflet + OpenStreetMap): un círculo por provincia con incidencias sin resolver, situado según las dos primeras cifras del código postal. Crece con el número de incidencias y se pone en ámbar o rojo según la carga.
- **Zonas:** cada código postal con incidencias recientes. En una zona con avería masiva, el botón *Resolver avería* cierra de una vez todas sus incidencias pendientes de ese servicio.
- **Abrir incidencia:** formulario para registrar una incidencia a mano.
- **Buscar incidencias:** filtros por zona, servicio, categoría, prioridad y estado, con el recuento de resultados. Cada incidencia se puede cerrar o reabrir, siempre con un comentario, que queda en su historial.

**Ciclo de vida de una incidencia:** `abierta` → `cerrada` → `reabierta` → `cerrada`… Solo se reabre lo que está cerrado, y las reabiertas siguen contando como pendientes (también para la detección de caídas masivas).

## Ejecución en local (Docker Compose)

Requisitos: Docker Desktop y, para la clasificación con IA, la AWS CLI configurada (`aws configure`). Para trabajar sin AWS, pon `IA_ACTIVADA=false` en el `.env`.

```bash
cp .env.example .env        # en Windows PowerShell: copy .env.example .env  (y cambia las contraseñas)
docker compose up -d --build
```

| Servicio | URL |
|---|---|
| Panel de soporte | http://localhost:8000 |
| API (documentación interactiva) | http://localhost:8000/docs |
| Grafana (usuario `admin`) | http://localhost:3000 |
| Prometheus (alertas) | http://localhost:9090/alerts |
| Alertmanager | http://localhost:9093 |

Simular una caída masiva:

```bash
docker compose run --rm simulador normal                              # terminal 1: ruido de fondo
docker compose run --rm simulador averia --cp 28005 --tipo fibra      # terminal 2: la avería
```

Parar todo: `docker compose down`

## Tests e integración continua

La API tiene tests automáticos (`app/tests/`) que se ejecutan contra un PostgreSQL real. Comprueban, entre otras cosas, que una zona se marca como caída masiva justo al llegar al umbral y no antes.

Ejecutarlos en local (con Docker, sin instalar Python):

```bash
docker compose run --rm -v "${PWD}/app:/app" api sh -c "pip install -q -r requirements-dev.txt && pytest -v"
```

En cada `git push`, GitHub Actions (`.github/workflows/ci.yml`) ejecuta:

| Job | Qué hace |
|---|---|
| Tests y lint | Ruff + pytest contra un PostgreSQL de servicio |
| Validar Terraform y Kubernetes | `terraform fmt -check`, `terraform validate` y `kubectl kustomize k8s` |
| Imágenes | Si lo anterior pasa, construye las imágenes de la API y del simulador y, en `main`, las publica en GitHub Container Registry (`ghcr.io/ccleren/spotter-api`, `ghcr.io/ccleren/spotter-simulador`) |

## Despliegue en AWS (EKS)

Requisitos: AWS CLI configurada, Terraform, kubectl, Helm y Docker. Los comandos están en PowerShell.

> El clúster cuesta unos 0,25 $/h mientras existe. Destrúyelo al terminar (último apartado).

### 1. Infraestructura

```powershell
cd infra
terraform init
terraform apply          # unos 15 minutos
cd ..

aws eks update-kubeconfig --region eu-west-1 --name spotter-eks
kubectl get nodes        # deben aparecer 2 nodos en estado Ready
```

### 2. Imágenes en ECR

```powershell
$ACCOUNT = aws sts get-caller-identity --query Account --output text
$ECR = "$ACCOUNT.dkr.ecr.eu-west-1.amazonaws.com"

aws ecr get-login-password --region eu-west-1 | docker login --username AWS --password-stdin $ECR

docker build -t "$ECR/spotter-api:1.0" ./app
docker push "$ECR/spotter-api:1.0"

docker build -t "$ECR/spotter-simulador:1.0" ./simulador
docker push "$ECR/spotter-simulador:1.0"
```

### 3. Aplicación

```powershell
kubectl create namespace spotter
kubectl create secret generic spotter-db -n spotter `
  --from-literal=POSTGRES_USER=spotter `
  --from-literal=POSTGRES_PASSWORD=<elige-una-contraseña> `
  --from-literal=POSTGRES_DB=spotter

# Sustituye ACCOUNT_ID por tu cuenta al vuelo, sin modificar los archivos del repositorio
kubectl kustomize k8s | ForEach-Object { $_ -replace 'ACCOUNT_ID', $ACCOUNT } | kubectl apply -f -

kubectl get pods -n spotter -w      # esperar a que todos estén Running (Ctrl+C para salir)
kubectl get svc spotter-api -n spotter   # EXTERNAL-IP = dirección pública de la API
```

La dirección del balanceador tarda 2-3 minutos en responder: `http://<EXTERNAL-IP>/health`

### 4. Monitorización

```powershell
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo update
helm install monitoring prometheus-community/kube-prometheus-stack `
  -n monitoring --create-namespace `
  -f monitoring/kube-prometheus-values.yaml `
  --set grafana.adminPassword=<elige-una-contraseña> `
  --timeout 10m

kubectl create configmap spotter-dashboard -n monitoring --from-file=monitoring/grafana/dashboards/spotter.json
kubectl label configmap spotter-dashboard -n monitoring grafana_dashboard=1

kubectl apply -f k8s/monitoring/
```

Acceso (cada comando en su propia terminal):

```powershell
kubectl port-forward svc/monitoring-grafana 3000:80 -n monitoring                         # http://localhost:3000
kubectl port-forward svc/monitoring-kube-prometheus-prometheus 9090 -n monitoring          # http://localhost:9090/alerts
kubectl port-forward svc/monitoring-kube-prometheus-alertmanager 9093 -n monitoring        # http://localhost:9093
```

### 5. Demo: simular una caída masiva

El simulador de ruido de fondo ya está corriendo en el clúster (`simulador-normal`). Para lanzar la avería:

```powershell
(Get-Content k8s/demo/averia-job.yaml) -replace 'ACCOUNT_ID', $ACCOUNT | kubectl create -f -
```

### 6. Destruir todo (importante)

El orden importa: primero se borra lo que Kubernetes ha creado en AWS (el balanceador y el disco de PostgreSQL); si no, quedan recursos huérfanos que siguen cobrando y Terraform no puede borrar la VPC.

```powershell
helm uninstall monitoring -n monitoring
kubectl delete namespace spotter monitoring
# Esperar 2-3 minutos a que AWS elimine el balanceador y el disco
cd infra                 # terraform destroy debe ejecutarse dentro de infra/, donde está el estado
terraform destroy
```

Comprobar que no queda nada cobrando (ambos comandos deben devolver `[]`):

```powershell
aws ec2 describe-volumes --filters Name=tag-key,Values=kubernetes.io/created-for/pvc/name --query "Volumes[].VolumeId"
aws elb describe-load-balancers --query "LoadBalancerDescriptions[].LoadBalancerName"
```
