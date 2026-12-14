# Cluster de Kubernetes gestionado por AWS (EKS) y su grupo de nodos.

resource "aws_eks_cluster" "principal" {
  name     = "${var.proyecto}-eks"
  role_arn = aws_iam_role.cluster.arn
  # Sin "version": EKS usa la version de Kubernetes por defecto (con soporte estandar)

  vpc_config {
    subnet_ids              = aws_subnet.publica[*].id
    endpoint_public_access  = true
    endpoint_private_access = true
  }

  access_config {
    authentication_mode = "API_AND_CONFIG_MAP"
    # El usuario que ejecuta Terraform (spotter-terraform) queda como administrador del cluster
    bootstrap_cluster_creator_admin_permissions = true
  }

  depends_on = [aws_iam_role_policy_attachment.cluster]
}

resource "aws_eks_node_group" "principal" {
  cluster_name    = aws_eks_cluster.principal.name
  node_group_name = "${var.proyecto}-nodos"
  node_role_arn   = aws_iam_role.nodos.arn
  subnet_ids      = aws_subnet.publica[*].id

  instance_types = [var.tipo_instancia_nodos]
  capacity_type  = var.tipo_capacidad
  disk_size      = 20

  scaling_config {
    desired_size = var.numero_nodos
    min_size     = 1
    max_size     = 3
  }

  depends_on = [aws_iam_role_policy_attachment.nodos]
}

# Agente de EKS Pod Identity: entrega a cada pod las credenciales de su propio rol de IAM
resource "aws_eks_addon" "pod_identity" {
  cluster_name = aws_eks_cluster.principal.name
  addon_name   = "eks-pod-identity-agent"

  depends_on = [aws_eks_node_group.principal]
}

# Driver para que Kubernetes pueda crear discos EBS (los usa PostgreSQL)
resource "aws_eks_addon" "ebs_csi" {
  cluster_name = aws_eks_cluster.principal.name
  addon_name   = "aws-ebs-csi-driver"

  # El driver obtiene sus credenciales con Pod Identity, no de los metadatos del nodo
  pod_identity_association {
    role_arn        = aws_iam_role.ebs_csi.arn
    service_account = "ebs-csi-controller-sa"
  }

  depends_on = [aws_eks_addon.pod_identity, aws_iam_role_policy_attachment.ebs_csi]
}

# La cuenta de servicio "spotter-api" de Kubernetes recibe las credenciales del rol de la API
resource "aws_eks_pod_identity_association" "api" {
  cluster_name    = aws_eks_cluster.principal.name
  namespace       = "spotter"
  service_account = "spotter-api"
  role_arn        = aws_iam_role.api.arn

  depends_on = [aws_eks_addon.pod_identity]
}
