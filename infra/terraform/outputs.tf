output "web_url" {
  value = "https://${aws_cloudfront_distribution.web.domain_name}"
}

output "region" {
  value = var.region
}

output "cloudfront_distribution_id" {
  value = aws_cloudfront_distribution.web.id
}

output "web_bucket" {
  value = aws_s3_bucket.web.bucket
}

output "ops_bucket" {
  value = aws_s3_bucket.ops.bucket
}

output "ecr_repository_url" {
  value = aws_ecr_repository.api.repository_url
}

output "app_instance_id" {
  value = aws_instance.app.id
}

output "app_instance_arch" {
  value = startswith(var.app_instance_type, "t4g") || startswith(var.app_instance_type, "t9g") ? "arm64" : "amd64"
}

output "db_endpoint" {
  value = aws_db_instance.main.address
}

# Repository variable AWS_DEPLOY_ROLE_ARN for .github/workflows/deploy.yml.
output "github_deploy_role_arn" {
  value = var.github_deploy_enabled ? aws_iam_role.github_deploy[0].arn : ""
}

output "deploy_config_param" {
  value = aws_ssm_parameter.deploy_config.name
}
