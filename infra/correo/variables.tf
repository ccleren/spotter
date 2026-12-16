variable "region" {
  description = "Region de Amazon SES"
  type        = string
  default     = "eu-west-1"
}

variable "correo_alertas" {
  description = "Correo que envia y recibe las alertas. Se define en terraform.tfvars (no se sube a git)"
  type        = string
}
