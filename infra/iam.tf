# Roles de IAM: uno para el plano de control de EKS y otro para los nodos.

# --- Rol del cluster ---
resource "aws_iam_role" "cluster" {
  name = "${var.proyecto}-eks-cluster"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "eks.amazonaws.com" }
      Action    = ["sts:AssumeRole", "sts:TagSession"]
    }]
  })
}

resource "aws_iam_role_policy_attachment" "cluster" {
  role       = aws_iam_role.cluster.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonEKSClusterPolicy"
}

# --- Rol de los nodos ---
resource "aws_iam_role" "nodos" {
  name = "${var.proyecto}-eks-nodos"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "ec2.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy_attachment" "nodos" {
  for_each = toset([
    "arn:aws:iam::aws:policy/AmazonEKSWorkerNodePolicy",             # unirse al cluster
    "arn:aws:iam::aws:policy/AmazonEKS_CNI_Policy",                  # red de los pods
    "arn:aws:iam::aws:policy/AmazonEC2ContainerRegistryReadOnly",    # descargar imagenes de ECR
    "arn:aws:iam::aws:policy/service-role/AmazonEBSCSIDriverPolicy", # discos para PostgreSQL
  ])

  role       = aws_iam_role.nodos.name
  policy_arn = each.value
}
