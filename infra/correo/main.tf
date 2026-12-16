# Verificacion del correo en SES: AWS envia un enlace de confirmacion a esta direccion.
# Mientras la cuenta de SES este en modo sandbox, solo se puede enviar a direcciones verificadas.
resource "aws_ses_email_identity" "alertas" {
  email = var.correo_alertas
}

# Usuario de IAM solo para que Alertmanager envie correo por SMTP.
# No puede hacer nada mas: solo enviar como la direccion verificada.
resource "aws_iam_user" "alertmanager" {
  name = "spotter-alertmanager-smtp"
}

resource "aws_iam_user_policy" "enviar_correo" {
  name = "enviar-alertas-por-ses"
  user = aws_iam_user.alertmanager.name

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["ses:SendRawEmail"]
      Resource = aws_ses_email_identity.alertas.arn
    }]
  })
}

# Credenciales SMTP: el usuario es el ID de la clave y la contrasena se deriva de ella.
# Quedan en el estado local de Terraform (excluido de git) y se leen con "terraform output".
resource "aws_iam_access_key" "alertmanager" {
  user = aws_iam_user.alertmanager.name
}
