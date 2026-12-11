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

  # Todas las piezas llevan estas etiquetas: facilita ver el coste del proyecto en AWS
  default_tags {
    tags = {
      Project   = var.proyecto
      ManagedBy = "terraform"
    }
  }
}
