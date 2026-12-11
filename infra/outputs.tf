output "nombre_cluster" {
  value = aws_eks_cluster.principal.name
}

output "region" {
  value = var.region
}

output "ecr_api" {
  description = "URL del repositorio de la imagen de la API"
  value       = aws_ecr_repository.imagenes["api"].repository_url
}

output "ecr_simulador" {
  description = "URL del repositorio de la imagen del simulador"
  value       = aws_ecr_repository.imagenes["simulador"].repository_url
}

output "configurar_kubectl" {
  description = "Comando para conectar kubectl al cluster"
  value       = "aws eks update-kubeconfig --region ${var.region} --name ${aws_eks_cluster.principal.name}"
}
