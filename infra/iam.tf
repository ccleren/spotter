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
    "arn:aws:iam::aws:policy/AmazonEKSWorkerNodePolicy",          # unirse al cluster
    "arn:aws:iam::aws:policy/AmazonEKS_CNI_Policy",               # red de los pods
    "arn:aws:iam::aws:policy/AmazonEC2ContainerRegistryReadOnly", # descargar imagenes de ECR
  ])

  role       = aws_iam_role.nodos.name
  policy_arn = each.value
}

# --- Rol del driver de discos EBS (EKS Pod Identity) ---
# El driver tiene su propio rol en lugar de usar los permisos del nodo:
# solo ese pod puede crear y borrar discos, no cualquier cosa que corra en el nodo.
resource "aws_iam_role" "ebs_csi" {
  name = "${var.proyecto}-ebs-csi"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "pods.eks.amazonaws.com" }
      Action    = ["sts:AssumeRole", "sts:TagSession"]
    }]
  })
}

resource "aws_iam_role_policy_attachment" "ebs_csi" {
  role       = aws_iam_role.ebs_csi.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonEBSCSIDriverPolicy"
}

# --- Rol de la API (EKS Pod Identity): solo puede invocar el modelo de IA ---
data "aws_caller_identity" "actual" {}

resource "aws_iam_role" "api" {
  name = "${var.proyecto}-api"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "pods.eks.amazonaws.com" }
      Action    = ["sts:AssumeRole", "sts:TagSession"]
    }]
  })
}

resource "aws_iam_role_policy" "api_bedrock" {
  name = "invocar-modelo-ia"
  role = aws_iam_role.api.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Action = ["bedrock:InvokeModel"]
      Resource = [
        # El perfil de inferencia europeo...
        "arn:aws:bedrock:${var.region}:${data.aws_caller_identity.actual.account_id}:inference-profile/${var.modelo_bedrock}",
        # ...y el modelo en las regiones europeas a las que el perfil reparte las peticiones
        "arn:aws:bedrock:*::foundation-model/${trimprefix(var.modelo_bedrock, "eu.")}",
      ]
    }]
  })
}
