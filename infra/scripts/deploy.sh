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
set -euo pipefail

target=${1:-all}
root=$(cd "$(dirname "$0")/../.." && pwd)
tf="terraform -chdir=$root/infra/terraform"

out() { $tf output -raw "$1"; }
region=$(out region)
export AWS_REGION=$region

tag=$(git -C "$root" rev-parse --short=12 HEAD)
if [ -n "$(git -C "$root" status --porcelain)" ]; then
  tag="$tag-dirty-$(date +%Y%m%d%H%M%S)"
fi

deploy_backend() {
  local repo arch instance command_id status
  repo=$(out ecr_repository_url)
  arch=$(out app_instance_arch)
  instance=$(out app_instance_id)

  echo "==> Building $repo:$tag (linux/$arch)"
  aws ecr get-login-password | docker login --username AWS --password-stdin "${repo%%/*}"
  docker buildx build --platform "linux/$arch" -t "$repo:$tag" --push "$root/backend"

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

  aws cloudfront create-invalidation --distribution-id "$(out cloudfront_distribution_id)" \
    --paths "/*" --query Invalidation.Id --output text >/dev/null
}

case $target in
  backend) deploy_backend ;;
  frontend) deploy_frontend ;;
  all) deploy_backend && deploy_frontend ;;
  *) echo "usage: $0 [all|backend|frontend]" >&2; exit 2 ;;
esac

echo "==> Done: $(out web_url)"
