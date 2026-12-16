# Infraestructura PERMANENTE del correo de alertas (Amazon SES).
# Va en una carpeta y un estado de Terraform propios para que el "terraform destroy"
# del cluster no la borre: asi el correo verificado y las credenciales se conservan.
# Todo lo de aqui es gratuito mientras no se envien correos (y enviarlos cuesta centimos).

terraform {
  required_version = ">= 1.6"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}

provider "aws" {
  region = var.region

  default_tags {
    tags = {
      Project   = "spotter"
      ManagedBy = "terraform"
    }
  }
}
