# AWS Deployment, Verification & Cleanup Guide

**Project:** Shaadi Seating Solver  
**Team:** IV Bits  
**AWS Account:** `136725693644`  
**AWS Region:** `ap-southeast-2` (Sydney)  
**AWS CLI Profile:** `komal`

---

## 1. Deployed Resources (`dev` Environment)

| Resource | Identifier / Endpoint | Purpose |
| :--- | :--- | :--- |
| **AWS Amplify App** | `d1qb2aqi9nou91` (`https://main.d1qb2aqi9nou91.amplifyapp.com`) | Hosts React + Vite production frontend (`main` branch) |
| **API Gateway HTTP API** | `https://1uknhaqgw4.execute-api.ap-southeast-2.amazonaws.com/dev` | Protected REST API with Cognito JWT authorizer & CORS |
| **Cognito User Pool** | `ap-southeast-2_e4gGJZbKV` (Client ID: `7j7ogcvlc6idmcfrr1t71g0vtq`) | Organizer sign-up, verification, and JWT authentication |
| **Step Functions** | `arn:aws:states:ap-southeast-2:136725693644:stateMachine:shaadi-optimization-dev` | Async `ValidateAndPrecheck -> RunSolver -> VerifyAndPersist` workflow |
| **Lambda Functions** | `shaadi-api-dev`, `shaadi-precheck-dev`, `shaadi-solver-dev`, `shaadi-persist-dev` | Python 3.12 (`x86_64`) API & CP-SAT solver runtimes |
| **DynamoDB Table** | `shaadi-seating-dev` (`PAY_PER_REQUEST`, `expires_at` TTL) | Single-table event, guest, table, constraint, job, and plan store |
| **S3 Buckets** | `shaadi-sam-artifacts-136725693644`, `shaadi-seating-artifacts-dev-136725693644` | SAM deployment artifacts & >200 KB snapshot overflow (7-day expiry) |
| **CloudWatch Logs & Alarms** | 14-day retention log groups + 5 operational alarms | Structured PII-safe JSON logs, Lambda errors, SFN failures, DynamoDB throttles |

---

## 2. Rebuilding & Deploying Backend Updates

Because Windows does not ship GNU `make` or Docker by default, `scripts/build_sam_artifacts.py` packages Linux x86_64 (`manylinux_2_28_x86_64` / `manylinux_2_27_x86_64` / `manylinux_2_17_x86_64`) Python 3.12 wheels via `infrastructure/package_function.py` into `.aws-sam/build/`:

```powershell
.\.venv\Scripts\python.exe scripts/build_sam_artifacts.py
sam deploy `
  --template-file .aws-sam/build/template.yaml `
  --stack-name shaadi-seating-dev `
  --s3-bucket shaadi-sam-artifacts-136725693644 `
  --region ap-southeast-2 `
  --profile komal `
  --capabilities CAPABILITY_IAM `
  --no-confirm-changeset `
  --no-fail-on-empty-changeset `
  --parameter-overrides "Environment=dev" "AllowedOrigin=https://main.d1qb2aqi9nou91.amplifyapp.com" `
  --tags "project=shaadi-seating-solver environment=dev team=iv-bits"
```

---

## 3. Cost Controls & Safeguards

- **Serverless Pay-Per-Use:** No always-on EC2, ECS, RDS, or NAT Gateways.
- **DynamoDB:** `PAY_PER_REQUEST` billing + `expires_at` TTL for idempotency/snapshot cleanup.
- **S3 & Logs:** 7-day lifecycle expiration on snapshot objects; 14-day log retention on all 5 CloudWatch log groups.
- **Budget Alert Recommendation:** Set a monthly AWS Budget alert (e.g. USD \$5 threshold) in AWS Billing & Cost Management on account `136725693644`.

---

## 4. Cleanup Commands (After Hackathon Judging)

Run only when you want to tear down the deployed resources in account `136725693644`:

```powershell
# 1. Remove Amplify frontend hosting app
aws amplify delete-app --app-id d1qb2aqi9nou91 --profile komal --region ap-southeast-2

# 2. Empty overflow S3 bucket if non-empty, then delete the CloudFormation/SAM stack
aws s3 rm s3://shaadi-seating-artifacts-dev-136725693644 --recursive --profile komal --region ap-southeast-2
sam delete --stack-name shaadi-seating-dev --region ap-southeast-2 --profile komal --no-prompts
```
