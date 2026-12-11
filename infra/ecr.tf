# Repositorios privados de imagenes Docker

resource "aws_ecr_repository" "imagenes" {
  for_each = toset(["api", "simulador"])

  name                 = "${var.proyecto}-${each.key}"
  image_tag_mutability = "MUTABLE"
  force_delete         = true # permite borrar el repositorio con imagenes dentro al hacer terraform destroy

  image_scanning_configuration {
    scan_on_push = true # analiza vulnerabilidades al subir cada imagen
  }
}
