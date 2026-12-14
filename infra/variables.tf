variable "region" {
  description = "Region de AWS donde se despliega todo"
  type        = string
  default     = "eu-west-1"
}

variable "proyecto" {
  description = "Nombre del proyecto, usado como prefijo de los recursos"
  type        = string
  default     = "spotter"
}

variable "tipo_instancia_nodos" {
  description = "Tipo de instancia EC2 de los nodos de Kubernetes"
  type        = string
  default     = "t3.medium"
}

variable "numero_nodos" {
  description = "Numero de nodos con el que arranca el cluster"
  type        = number
  default     = 2
}

variable "tipo_capacidad" {
  description = "ON_DEMAND (estable) o SPOT (mas barato, AWS puede retirar el nodo)"
  type        = string
  default     = "ON_DEMAND"
}

variable "modelo_bedrock" {
  description = "Perfil de inferencia de Bedrock que usa la API para clasificar incidencias"
  type        = string
  default     = "eu.amazon.nova-micro-v1:0"
}
