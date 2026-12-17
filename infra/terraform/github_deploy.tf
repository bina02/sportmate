# Continuous deployment from GitHub Actions (.github/workflows/deploy.yml).
#
# GitHub signs a short-lived OIDC token for each workflow run; AWS trades it for
# temporary credentials of the role below. No access key is stored anywhere. The role
# trusts only jobs of this repository that run in the `production` environment, which
# GitHub limits to the main branch, so a pull request (even from a fork) can't deploy.

variable "github_repository" {
  description = "owner/name of the repository that may deploy."
  type        = string
  default     = "bina02/sportmate"
}

# GitHub puts these numeric ids in the token's subject for repositories created or
# renamed since July 2026 ("repo:owner@<owner id>/name@<repo id>:..."). They never
# change, even on a rename. gh api repos/<owner>/<name> --jq '.owner.id, .id'
variable "github_owner_id" {
  type    = number
  default = 172256267
}

variable "github_repository_id" {
  type    = number
  default = 1493799816
}

variable "github_deploy_enabled" {
  description = "Create the OIDC provider and deploy role for GitHub Actions."
  type        = bool
  default     = true
}

locals {
  github_deploy = var.github_deploy_enabled ? 1 : 0
  # What the workflow needs to know about this stack; read at deploy time, so it stays
  # right when Terraform replaces something.
  deploy_config_param = "/sportmate-deploy/${var.environment}/config"
  # Commits the workflow last deployed, to tell which half changed since.
  deployed_param_prefix = "/sportmate-deploy/${var.environment}/deployed-"
}

resource "aws_iam_openid_connect_provider" "github" {
  count = local.github_deploy

  url            = "https://token.actions.githubusercontent.com"
  client_id_list = ["sts.amazonaws.com"]
}

data "aws_iam_policy_document" "github_assume" {
  count = local.github_deploy

  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]
    principals {
      type        = "Federated"
      identifiers = [aws_iam_openid_connect_provider.github[0].arn]
    }
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:sub"
      # Both subject formats: ids (this repository's) and the classic name-only one.
      values = [
        "repo:${split("/", var.github_repository)[0]}@${var.github_owner_id}/${split("/", var.github_repository)[1]}@${var.github_repository_id}:environment:production",
        "repo:${var.github_repository}:environment:production",
      ]
    }
  }
}

resource "aws_iam_role" "github_deploy" {
  count = local.github_deploy

  name                 = "${local.name}-github-deploy"
  assume_role_policy   = data.aws_iam_policy_document.github_assume[0].json
  max_session_duration = 3600
}

data "aws_iam_policy_document" "github_deploy" {
  statement {
    sid       = "ReadDeployConfig"
    actions   = ["ssm:GetParameter"]
    resources = ["arn:aws:ssm:${var.region}:${data.aws_caller_identity.current.account_id}:parameter/sportmate-deploy/${var.environment}/*"]
  }

  statement {
    sid       = "RecordDeployedCommit"
    actions   = ["ssm:PutParameter"]
    resources = ["arn:aws:ssm:${var.region}:${data.aws_caller_identity.current.account_id}:parameter${local.deployed_param_prefix}*"]
  }

  statement {
    sid       = "EcrLogin"
    actions   = ["ecr:GetAuthorizationToken"]
    resources = ["*"]
  }

  statement {
    sid = "PushImage"
    actions = [
      "ecr:BatchCheckLayerAvailability",
      "ecr:BatchGetImage",
      "ecr:CompleteLayerUpload",
      "ecr:DescribeImages",
      "ecr:GetDownloadUrlForLayer",
      "ecr:InitiateLayerUpload",
      "ecr:PutImage",
      "ecr:UploadLayerPart",
    ]
    resources = [aws_ecr_repository.api.arn]
  }

  statement {
    sid       = "UploadComposeFile"
    actions   = ["s3:PutObject"]
    resources = ["${aws_s3_bucket.ops.arn}/docker-compose.yml"]
  }

  statement {
    sid       = "ListWebBucket"
    actions   = ["s3:ListBucket"]
    resources = [aws_s3_bucket.web.arn]
  }

  statement {
    sid       = "SyncWebBucket"
    actions   = ["s3:PutObject", "s3:DeleteObject"]
    resources = ["${aws_s3_bucket.web.arn}/*"]
  }

  statement {
    sid       = "InvalidateCdn"
    actions   = ["cloudfront:CreateInvalidation", "cloudfront:GetInvalidation"]
    resources = [aws_cloudfront_distribution.web.arn]
  }

  statement {
    # Run Command can only run the deploy script on the app server.
    sid     = "RunDeployOnAppServer"
    actions = ["ssm:SendCommand"]
    resources = [
      "arn:aws:ec2:${var.region}:${data.aws_caller_identity.current.account_id}:instance/${aws_instance.app.id}",
      "arn:aws:ssm:${var.region}::document/AWS-RunShellScript",
    ]
  }

  statement {
    sid       = "ReadDeployResult"
    actions   = ["ssm:GetCommandInvocation"]
    resources = ["*"]
  }

  statement {
    sid       = "AlertOnFailure"
    actions   = ["sns:Publish"]
    resources = [aws_sns_topic.alerts.arn]
  }
}

resource "aws_iam_role_policy" "github_deploy" {
  count = local.github_deploy

  name   = "deploy"
  role   = aws_iam_role.github_deploy[0].id
  policy = data.aws_iam_policy_document.github_deploy.json
}

# Not secret: names and ids only. infra/scripts/deploy.sh reads it when
# SPORTMATE_DEPLOY_CONFIG names it, instead of `terraform output` (which needs the
# state, and the state holds passwords).
resource "aws_ssm_parameter" "deploy_config" {
  name = local.deploy_config_param
  type = "String"
  value = jsonencode({
    region                     = var.region
    web_url                    = "https://${aws_cloudfront_distribution.web.domain_name}"
    web_bucket                 = aws_s3_bucket.web.bucket
    ops_bucket                 = aws_s3_bucket.ops.bucket
    cloudfront_distribution_id = aws_cloudfront_distribution.web.id
    ecr_repository_url         = aws_ecr_repository.api.repository_url
    app_instance_id            = aws_instance.app.id
    app_instance_arch          = startswith(var.app_instance_type, "t4g") || startswith(var.app_instance_type, "t9g") ? "arm64" : "amd64"
    alerts_topic_arn           = aws_sns_topic.alerts.arn
    deployed_param_prefix      = local.deployed_param_prefix
  })
}
