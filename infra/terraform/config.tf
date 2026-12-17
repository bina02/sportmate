# Runtime configuration for the containers, kept in SSM Parameter Store (standard
# parameters are free). The app server reads everything under the path into its
# .env on each deploy, so nothing secret lives in the image, the repo or user data.

resource "random_password" "jwt" {
  length  = 64
  special = false
}

# Key for the hashes of phone numbers and LINE ids kept after accounts are deleted
# (docs/phone-verification.md). It must never change: a new key would make every kept
# hash unrecognisable, and people could reset their attendance record.
resource "random_password" "account_key" {
  length  = 64
  special = false
}

# Sent by CloudFront to the API origin in X-Origin-Verify (frontend.tf); the API refuses
# requests without it, so the server cannot be reached through someone else's
# distribution. Rotating it: change both at once and expect a few minutes of 403s.
resource "random_password" "origin_verify" {
  length  = 48
  special = false
}

locals {
  param_path = "/sportmate/${var.environment}/"
  web_origin = "https://${aws_cloudfront_distribution.web.domain_name}"

  secure_params = {
    DATABASE_URL         = "postgresql+asyncpg://${aws_db_instance.main.username}:${random_password.db.result}@${aws_db_instance.main.address}:${aws_db_instance.main.port}/${aws_db_instance.main.db_name}?ssl=require"
    JWT_SECRET           = random_password.jwt.result
    ACCOUNT_KEY_SECRET   = random_password.account_key.result
    ORIGIN_VERIFY_SECRET = random_password.origin_verify.result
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
    # CloudFront appends the viewer's address to X-Forwarded-For (per-IP rate limits).
    FORWARDED_PROXY_HOPS = "1"
    # Firebase project that sends the SMS codes; unset turns phone verification off.
    FIREBASE_PROJECT_ID = var.firebase_project_id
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
