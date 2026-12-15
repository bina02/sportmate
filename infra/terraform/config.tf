# Runtime configuration for the containers, kept in SSM Parameter Store (standard
# parameters are free). The app server reads everything under the path into its
# .env on each deploy, so nothing secret lives in the image, the repo or user data.

resource "random_password" "jwt" {
  length  = 64
  special = false
}

locals {
  param_path = "/sportmate/${var.environment}/"
  web_origin = "https://${aws_cloudfront_distribution.web.domain_name}"

  secure_params = {
    DATABASE_URL = "postgresql+asyncpg://${aws_db_instance.main.username}:${random_password.db.result}@${aws_db_instance.main.address}:${aws_db_instance.main.port}/${aws_db_instance.main.db_name}?ssl=require"
    JWT_SECRET   = random_password.jwt.result
  }

  plain_params = {
    APP_ENV          = var.environment
    LOG_LEVEL        = "INFO"
    CORS_ORIGINS     = local.web_origin
    CAPACITY_GUARD   = "conditional_update"
    VAPID_PUBLIC_KEY = var.vapid_public_key
    VAPID_SUBJECT    = var.vapid_subject
    MEDIA_STORAGE    = "s3"
    MEDIA_BUCKET     = aws_s3_bucket.media.bucket
  }
}

resource "aws_ssm_parameter" "secure" {
  for_each = local.secure_params

  name  = "${local.param_path}${each.key}"
  type  = "SecureString"
  value = each.value
}

resource "aws_ssm_parameter" "plain" {
  # SSM refuses empty values, so unset optional settings are simply left out.
  for_each = { for k, v in local.plain_params : k => v if v != "" }

  name  = "${local.param_path}${each.key}"
  type  = "String"
  value = each.value
}

resource "aws_ssm_parameter" "vapid_private_key" {
  count = var.vapid_private_key == "" ? 0 : 1

  name  = "${local.param_path}VAPID_PRIVATE_KEY"
  type  = "SecureString"
  value = var.vapid_private_key
}
