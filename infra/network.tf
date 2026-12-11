# Red del proyecto: una VPC con dos subredes publicas en dos zonas de disponibilidad.
# EKS exige al menos dos zonas. Se usan subredes publicas y no hay NAT Gateway
# para no pagar unos 0,045 $/h extra: suficiente para un proyecto de demostracion.

data "aws_availability_zones" "disponibles" {
  state = "available"
}

resource "aws_vpc" "principal" {
  cidr_block           = "10.0.0.0/16"
  enable_dns_support   = true
  enable_dns_hostnames = true

  tags = { Name = "${var.proyecto}-vpc" }
}

resource "aws_internet_gateway" "principal" {
  vpc_id = aws_vpc.principal.id

  tags = { Name = "${var.proyecto}-igw" }
}

resource "aws_subnet" "publica" {
  count = 2

  vpc_id                  = aws_vpc.principal.id
  cidr_block              = cidrsubnet(aws_vpc.principal.cidr_block, 8, count.index) # 10.0.0.0/24 y 10.0.1.0/24
  availability_zone       = data.aws_availability_zones.disponibles.names[count.index]
  map_public_ip_on_launch = true

  tags = {
    Name = "${var.proyecto}-publica-${count.index + 1}"
    # Estas etiquetas le dicen a Kubernetes donde puede crear balanceadores publicos
    "kubernetes.io/role/elb"                    = "1"
    "kubernetes.io/cluster/${var.proyecto}-eks" = "shared"
  }
}

resource "aws_route_table" "publica" {
  vpc_id = aws_vpc.principal.id

  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.principal.id
  }

  tags = { Name = "${var.proyecto}-rt-publica" }
}

resource "aws_route_table_association" "publica" {
  count = 2

  subnet_id      = aws_subnet.publica[count.index].id
  route_table_id = aws_route_table.publica.id
}
