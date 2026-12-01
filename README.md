# Serverless URL Shortener on AWS

[![ci](https://github.com/dhramns/aws-serverless-api/actions/workflows/ci.yml/badge.svg)](https://github.com/dhramns/aws-serverless-api/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.12-3776AB?logo=python)
![AWS Lambda](https://img.shields.io/badge/AWS-Lambda%20%7C%20API%20Gateway%20%7C%20DynamoDB-FF9900?logo=amazonaws)

A production-style serverless API: **API Gateway HTTP API → Lambda (Python, arm64) → DynamoDB**. It's deployed with Terraform from GitHub Actions over OIDC and smoke-tested after every deploy.

It costs effectively nothing at rest: pay-per-request DynamoDB, no servers and no NAT.

## API

| Method | Path | Description |
|---|---|---|
| `POST` | `/links` | Body `{"url": "...", "code": "optional-custom", "ttl_days": 7}` returns `201` with the short URL |
| `GET` | `/{code}` | `301` redirect to the target, counting the click |
| `GET` | `/links/{code}` | Stats: target, clicks, created and expiry times |
| `GET` | `/health` | Liveness check |

```bash
curl -X POST "$API/links" -H 'content-type: application/json' -d '{"url":"https://github.com"}'
# {"code":"aZ3k9Qp","url":"https://github.com","clicks":0,"created_at":1764500000,"short_url":"https://.../aZ3k9Qp"}
```

## Architecture

![Architecture](docs/architecture.png)

<details><summary>Mermaid source</summary>

```mermaid
flowchart LR
  U[Client] -->|HTTPS| APIGW[API Gateway HTTP API<br/>throttling + access logs]
  APIGW -->|AWS_PROXY v2| L[Lambda python3.12 arm64<br/>X-Ray tracing, JSON logs]
  L -->|GetItem / PutItem / UpdateItem| D[(DynamoDB<br/>on-demand, PITR, TTL)]
  L --> CW[CloudWatch Logs]
  CW --> AL[Alarms: errors, throttles,<br/>5xx, p99 latency] --> SNS[SNS → email]
  GH[GitHub Actions] -- OIDC --> IAM[Deploy role] --> TF[Terraform apply] --> APIGW
```

</details>

## Engineering details worth a look

- **Clicks are counted atomically.** The redirect is a single `UpdateItem` with `ADD clicks :one`, conditioned on the link existing and not having expired. There's no read-then-write race.
- **Codes are allocated collision-safely.** `PutItem` uses `attribute_not_exists(code)` and retries with a new random code if it clashes.
- **SSRF and abuse guard.** Links to `localhost`, private, link-local and metadata addresses (`169.254.169.254`) are rejected.
- **Expiry is enforced in two places.** DynamoDB TTL cleans items up eventually, and the conditional expression blocks expired links immediately.
- **Hexagonal-ish design.** `LinkService` depends on a `Repository` protocol, so the unit tests use an in-memory fake and the integration tests run the real `DynamoRepository` against **moto**.
- **Least-privilege IAM.** Three DynamoDB actions on one table, and log writes to one log group.
- **Operational basics.** X-Ray tracing, structured JSON logs, access logs, throttling, and alarms with OK notifications.

## Run the tests

```bash
pip install -r requirements-dev.txt
pytest          # 50 tests: service rules, HTTP handler, DynamoDB via moto
ruff check .
```

## Deploy

1. Deploy [aws-secure-baseline-terraform](https://github.com/dhramns/aws-secure-baseline-terraform) with this repo in `github_repositories`. That gives you the OIDC deploy role.
2. Set the repository variables `AWS_DEPLOY_ROLE_ARN`, `AWS_REGION` and `TF_STATE_BUCKET`, and create a `prod` environment.
3. Push to `main`. The workflow runs `terraform apply` and then [`scripts/smoke_test.sh`](scripts/smoke_test.sh) against the live URL.

To deploy manually instead:

```bash
cd infra
terraform init -backend-config=bucket=<state-bucket> -backend-config=key=url-shortener.tfstate -backend-config=region=eu-west-2
terraform apply
../scripts/smoke_test.sh "$(terraform output -raw api_url)"
```

## Ideas for next steps

- Custom domain with ACM and Route 53
- WAF rate-based rule in front of the API
- QR code endpoint for each link
