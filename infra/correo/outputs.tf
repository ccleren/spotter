output "smtp_servidor" {
  value = "email-smtp.${var.region}.amazonaws.com:587"
}

output "smtp_usuario" {
  value     = aws_iam_access_key.alertmanager.id
  sensitive = true
}

output "smtp_password" {
  value     = aws_iam_access_key.alertmanager.ses_smtp_password_v4
  sensitive = true
}
