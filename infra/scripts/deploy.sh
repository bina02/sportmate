#!/usr/bin/env bash
# Build and ship SportMate to the AWS environment that infra/terraform created.
#
#   infra/scripts/deploy.sh            # backend and frontend
#   infra/scripts/deploy.sh backend    # API + worker image only
#   infra/scripts/deploy.sh frontend   # PWA only
#
# Needs: AWS CLI v2.32+ signed in with `aws login`, Docker (buildx), Node 22,
# Terraform, and VITE_GOOGLE_MAPS_API_KEY and VITE_FIREBASE_* in frontend/.env.local (Vite reads
# it for builds too).
#
# GitHub Actions (.github/workflows/deploy.yml) runs the same script without Terraform:
# it sets SPORTMATE_DEPLOY_CONFIG to the SSM parameter that holds the stack's names and
# ids (infra/terraform/github_deploy.tf), and AWS_REGION. That needs jq.
set -euo pipefail

target=${1:-all}
root=$(cd "$(dirname "$0")/../.." && pwd)

if [ -n "${SPORTMATE_DEPLOY_CONFIG:-}" ]; then
  config=$(aws ssm get-parameter --name "$SPORTMATE_DEPLOY_CONFIG" --query Parameter.Value --output text)
  out() { jq -er --arg k "$1" '.[$k]' <<<"$config"; }
else
  tf="terraform -chdir=$root/infra/terraform"
  out() { $tf output -raw "$1"; }
fi
region=$(out region)
export AWS_REGION=$region
web_url=$(out web_url)

tag=$(git -C "$root" rev-parse --short=12 HEAD)
if [ -n "$(git -C "$root" status --porcelain)" ]; then
  tag="$tag-dirty-$(date +%Y%m%d%H%M%S)"
fi

deploy_backend() {
  local repo arch instance command_id status
  repo=$(out ecr_repository_url)
  arch=$(out app_instance_arch)
  instance=$(out app_instance_id)

  # Tags are immutable in ECR, so a commit that was built before (a re-run, or a
  # rollback to an older commit) is deployed as it is.
  if aws ecr describe-images --repository-name "${repo#*/}" --image-ids "imageTag=$tag" >/dev/null 2>&1; then
    echo "==> $repo:$tag already exists, skipping the build"
  else
    echo "==> Building $repo:$tag (linux/$arch)"
    aws ecr get-login-password | docker login --username AWS --password-stdin "${repo%%/*}"
    docker buildx build --platform "linux/$arch" -t "$repo:$tag" --push "$root/backend"
  fi

  echo "==> Uploading compose file"
  aws s3 cp "$root/infra/docker-compose.prod.yml" "s3://$(out ops_bucket)/docker-compose.yml"

  echo "==> Deploying on $instance (migrations run first)"
  command_id=$(aws ssm send-command \
    --instance-ids "$instance" \
    --document-name AWS-RunShellScript \
    --comment "sportmate deploy $tag" \
    --parameters "commands=[\"/opt/sportmate/bin/deploy $tag\"],executionTimeout=[\"900\"]" \
    --query Command.CommandId --output text)

  # `aws ssm wait` gives up after 100 s; a first pull can take longer.
  while :; do
    status=$(aws ssm get-command-invocation --command-id "$command_id" --instance-id "$instance" \
      --query Status --output text 2>/dev/null || echo Pending)
    case $status in
      Pending | InProgress | Delayed) sleep 5 ;;
      *) break ;;
    esac
  done
  aws ssm get-command-invocation --command-id "$command_id" --instance-id "$instance" \
    --query '[StandardOutputContent, StandardErrorContent]' --output text
  [ "$status" = Success ] || { echo "Deploy failed: $status" >&2; exit 1; }

  echo "==> Checking $web_url/api/v1/health"
  # Through CloudFront, as users reach it. The server already checked itself locally.
  curl -fsS --retry 5 --retry-delay 5 --retry-all-errors "$web_url/api/v1/health"
  echo
}

deploy_frontend() {
  local bucket dist
  bucket=$(out web_bucket)
  dist=$root/frontend/dist

  echo "==> Building the PWA"
  (cd "$root/frontend" && npm ci && npm run build)

  echo "==> Uploading to s3://$bucket"
  # Hashed assets never change; everything else must be revalidated so a new
  # service worker and index.html reach users right after a deploy.
  aws s3 sync "$dist/assets" "s3://$bucket/assets" --delete \
    --cache-control "public, max-age=31536000, immutable"
  aws s3 sync "$dist" "s3://$bucket" --delete --exclude "assets/*" \
    --cache-control "no-cache"

  local distribution invalidation
  distribution=$(out cloudfront_distribution_id)
  invalidation=$(aws cloudfront create-invalidation --distribution-id "$distribution" \
    --paths "/*" --query Invalidation.Id --output text)

  echo "==> Waiting for CloudFront, then checking that $web_url serves this build"
  aws cloudfront wait invalidation-completed --distribution-id "$distribution" --id "$invalidation"
  # index.html names the hashed bundles, so it differs between builds.
  curl -fsS --retry 5 --retry-delay 5 --retry-all-errors "$web_url/" | cmp -s - "$dist/index.html" || {
    echo "CloudFront is not serving the new index.html" >&2
    exit 1
  }
}

case $target in
  backend) deploy_backend ;;
  frontend) deploy_frontend ;;
  all) deploy_backend && deploy_frontend ;;
  *) echo "usage: $0 [all|backend|frontend]" >&2; exit 2 ;;
esac

echo "==> Done: $web_url"
