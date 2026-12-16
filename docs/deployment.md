# Deployment (AWS)

SportMate runs in one AWS region behind CloudFront. Everything is defined in
Terraform under `infra/terraform`; the deploy is one script, `infra/scripts/deploy.sh`.

## Architecture

```mermaid
flowchart LR
    user([Browser / installed PWA])
    subgraph edge[CloudFront]
      cf[Distribution<br/>xxxx.cloudfront.net, HTTPS]
    end
    subgraph region[ap-southeast-2]
      s3[(S3<br/>PWA files)]
      subgraph vpc[VPC 10.20.0.0/16]
        subgraph pub[Public subnet]
          ec2[EC2 t4g.small<br/>Docker: api x2 workers, worker, redis]
        end
        subgraph priv[Private subnets, no internet route]
          rds[(RDS PostgreSQL 17<br/>+ PostGIS, db.t4g.micro)]
        end
      end
      ssm[SSM Parameter Store<br/>config and secrets]
      ecr[ECR<br/>API image]
      cw[CloudWatch<br/>logs, alarms]
    end
    user --> cf
    cf -- "/*" --> s3
    cf -- "/api/* (HTTP + WebSocket)" --> ec2
    ec2 --> rds
    ec2 -.-> ssm & ecr & cw
```

| Path | Goes to | Cache |
| --- | --- | --- |
| `/api/*` (REST and `/api/v1/ws`) | EC2, port 80 | none; all headers except Host forwarded |
| everything else | S3 (Origin Access Control) | hashed assets cached a year; `index.html`, `sw.js` revalidated |

A CloudFront Function rewrites extension-less paths (`/games/12`) to `/index.html`
on the static behavior only, so API 404s are not turned into HTML.

## Why this shape

**One origin for the app and the API.** The PWA calls `/api/v1` on its own host, so
CloudFront serving both means no CORS, cookies and the service worker share a scope,
and HTTPS (required for Web Push and home-screen install) comes from CloudFront's
default certificate before there is a custom domain.

**Managed database, self-run app server.** The data that matters is in PostgreSQL, so
that part gets automated backups with point-in-time restore (1 day: the free plan refuses longer retention; 7 after an upgrade), encrypted storage
and patching from RDS. The API, worker and Redis are stateless or rebuildable, so they
share one small instance. Redis keeps no data on disk: it carries live events, locks
and counters that PostgreSQL can rebuild.

**Costs fit the credits.** The account is on AWS's free plan (USD 100 credits plus up
to 100 more from onboarding activities, six months). Estimated monthly cost in Sydney:

| Item | USD / month (approx.) |
| --- | --- |
| EC2 t4g.small, on 24/7 | 15.5 |
| Public IPv4 (Elastic IP) | 3.6 |
| EBS gp3 20 GB | 1.9 |
| RDS db.t4g.micro, single-AZ | 19 |
| RDS gp3 20 GB + backups | 2.6 |
| CloudFront, S3, ECR, CloudWatch, SSM | within always-free limits |
| **Total** | **~43** |

A managed-everything layout (ALB + ECS + RDS + ElastiCache) would be about USD 75 and
use up the credits in about a month. Fargate and NAT gateways aren't available on the
free plan, and a NAT gateway alone would cost more than the app server.

**Things left out on purpose, and when to add them**

| Left out | Cost it avoids | Add it when |
| --- | --- | --- |
| Multi-AZ RDS | doubles the DB bill | real users depend on uptime |
| Load balancer + 2 app servers | ~USD 20 + another instance | one instance's CPU alarm fires regularly |
| ElastiCache | ~USD 13 | the API runs on more than one host (Redis must then be shared) |
| Custom domain | ~USD 15/year | before a public launch; then add ACM and a Route 53 alias |
| CI deploys from GitHub Actions | | the account's advanced features are on: the free plan blocks the IAM OIDC provider that keyless CI needs, and long-lived access keys are worse than deploying from a signed-in laptop |

**Region.** New-experience AWS accounts get one region per project from the contact
address; Japan maps to Sydney. CloudFront serves the PWA from edges in Japan, so only
API calls cross to Sydney (about 100 ms more per round trip than Tokyo).

## Security

- The app server's security group admits only CloudFront's origin-facing addresses
  (AWS-managed prefix list), on port 80. No SSH port: shell access is SSM Session
  Manager.
- That prefix list is shared by every CloudFront distribution of every AWS customer,
  so the security group alone would let anyone reach the API through a distribution of
  their own, skipping ours and forging `X-Forwarded-For` (which the per-IP login limit
  trusts). Our distribution therefore adds a secret header, `X-Origin-Verify`, to every
  request to the API origin (`random_password.origin_verify`, also in SSM as the
  SecureString `ORIGIN_VERIFY_SECRET`), and the API answers 403 to any request without
  it (`OriginVerifyMiddleware`, compared in constant time). `/api/v1/health` is exempt:
  Docker's health check and the deploy script call it on `127.0.0.1`. The API picks the
  secret up on the next deploy; on the first apply, let the distribution finish
  deploying (a few minutes) before running `deploy.sh`, or requests get 403 until it
  has. Rotating it (`terraform apply -replace=random_password.origin_verify`, then a
  deploy) means a few minutes of 403s.
- **Known limit: CloudFront reaches the server over plain HTTP** (`origin_protocol_policy
  = "http-only"`): the server has no domain name or certificate yet. Traffic between
  CloudFront and the instance, the secret header and access tokens included, crosses
  the internet unencrypted. Once there is a domain, give the origin a name with a
  certificate (or put a load balancer with ACM in front) and switch to `https-only`.
- The database accepts connections only from the app server's security group, sits in
  subnets with no internet route, and requires TLS (`?ssl=require`).
- Secrets (database URL, JWT secret, account key secret, origin secret, VAPID private
  key) are SSM SecureStrings. The server copies them into a root-only `.env` at deploy
  time; they aren't in the image, the repository or the instance's user data.
- The instance role can read only its own parameter path, its deploy bucket and its
  log groups, and write or delete objects under `media/` in the media bucket. IMDSv2
  is required, with a hop limit of 2 so the API container can use the role for S3
  (short-lived credentials, no stored access key). What the role can read in SSM is
  already in the container's `.env`, so this gives a container little it didn't have.
- Profile pictures are in a private bucket that only CloudFront can read (OAC), served
  at `/media/*`. See [media.md](media.md).
- Terraform state (which contains the generated passwords) is in a private,
  versioned, encrypted S3 bucket.

## Monitoring

Alarms e-mail `alert_email` through SNS (confirm the subscription e-mail once):

| Alarm | Action |
| --- | --- |
| EC2 system status check failed | recover the instance onto healthy hardware |
| EC2 instance status check failed 3 min | reboot |
| EC2 CPU > 80 % for 10 min; CPU credit balance < 20 | e-mail |
| `Traceback` / `ERROR` in api or worker logs ≥ 5 in 5 min | e-mail |
| RDS CPU > 80 %; free storage < 2 GiB; freeable memory < 64 MiB | e-mail |
| Budget: gross spend (before credits) over 50 / 80 / 100 %, or forecast over 100 % | e-mail |

Logs: CloudWatch Logs groups `/sportmate/prod/{api,worker,redis}`, kept 14 days.

## First deploy

On a Mac with Docker Desktop running:

```bash
brew install awscli terraform
aws login                                   # opens the browser; pick the project
aws configure set region ap-southeast-2
aws sts get-caller-identity                 # check it works

# 1. State bucket (once)
terraform -chdir=infra/terraform/bootstrap init
terraform -chdir=infra/terraform/bootstrap apply -var region=ap-southeast-2

# 2. Settings
cp infra/terraform/backend.hcl.example infra/terraform/backend.hcl         # bucket name from step 1
cp infra/terraform/terraform.tfvars.example infra/terraform/terraform.tfvars
docker compose run --rm api python -m scripts.vapid_keys                     # paste into tfvars

# 3. Infrastructure (RDS takes ~10 minutes)
terraform -chdir=infra/terraform init -backend-config=backend.hcl
terraform -chdir=infra/terraform apply

# 4. App
infra/scripts/deploy.sh
```

Then add the CloudFront address (`terraform output web_url`) to the Google Maps API
key's allowed referrers, and seed reference data once:

```bash
aws ssm start-session --target "$(terraform -chdir=infra/terraform output -raw app_instance_id)"
cd /opt/sportmate && sudo docker compose exec api python -m scripts.seed
```

## Runbook

| Task | How |
| --- | --- |
| Deploy | `infra/scripts/deploy.sh` (or `backend` / `frontend`). The image tag is the git commit; migrations run before the new containers start. |
| Roll back the API | `aws ssm send-command ... /opt/sportmate/bin/deploy <older tag>` (ECR keeps the last 10 images). Migrations don't roll back by themselves. |
| Shell on the server | `aws ssm start-session --target <instance id>` |
| Logs | CloudWatch console → Log groups → `/sportmate/prod/api`, or `aws logs tail /sportmate/prod/api --follow` |
| Change a setting | update the SSM parameter (or the Terraform variable), then deploy the backend again |
| Restore the database | RDS console → Automated backups → Restore to point in time; point `DATABASE_URL` at the new instance |
| Pause to save credits | stop the EC2 instance and the RDS instance (RDS restarts by itself after 7 days). The Elastic IP and storage still cost a little. |
| Tear down | set `db_deletion_protection = false`, apply, then `terraform destroy` (a final DB snapshot is kept) |
