# FogWatch — AWS Deployment Guide (`ap-south-1`)

This guide covers manual AWS Console deployment for FogWatch. No Terraform, CloudFormation, or live AWS resources have been provisioned by this repository.

---

## 1. Lambda Packaging

Run from the repository root:

```bash
chmod +x backend/scripts/package_lambdas.sh
bash backend/scripts/package_lambdas.sh
```

This outputs:
- `backend/dist/fogwatch-api.zip` — Handler: `fogwatch.api_handler.handler`
- `backend/dist/fogwatch-monitor.zip` — Handler: `fogwatch.monitor_handler.handler`

Archive layout places `fogwatch/` directly at the ZIP root (no nested `backend/` directory). `local_server.py`, `tests/`, `.venv/`, and `__pycache__` are excluded.

AWS Lambda **Python 3.12** includes `boto3`/`botocore`. To vendor dependencies explicitly, pass `--with-deps`.

---

## 2. DynamoDB Tables

Create two on-demand (`PAY_PER_REQUEST`) tables in `ap-south-1`:

1. **`FogWatchTrips`**
   - Partition key: `tripId` (String)
   - GSI: `status-nextCheckAt-index` (PK: `status` String, SK: `nextCheckAt` String, projection: `ALL`)
   - TTL attribute: `expiresAt` (enabled)

2. **`FogWatchObservations`**
   - Partition key: `airportCode` (String)
   - Sort key: `observedAt` (String)
   - TTL attribute: `expiresAt` (enabled, 7-day retention)

---

## 3. SNS Standard Topics

Create one **Standard** SNS topic per supported airport in `ap-south-1`:
- `FogWatch-VIDP`
- `FogWatch-VAAH`
- `FogWatch-VABB`
- `FogWatch-VOBL`
- `FogWatch-VOMM`
- `FogWatch-VOHS`
- `FogWatch-VECC`

Email subscriptions require passenger confirmation via the SNS confirmation link. Pending subscriptions are stored as `PENDING_CONFIRMATION`.

---

## 4. Lambda Environment Variables

Configure on **both** Lambda functions (Python 3.12, `ap-south-1`, recommended timeout 30s):

| Variable | Example / Default | Used By |
| :--- | :--- | :--- |
| `AWS_REGION` | `ap-south-1` | Both |
| `TRIPS_TABLE_NAME` | `FogWatchTrips` | Both |
| `OBSERVATIONS_TABLE_NAME` | `FogWatchObservations` | Both |
| `METAR_API_URL` | `https://aviationweather.gov/api/data/metar` | Both |
| `METAR_TIMEOUT_SECONDS` | `10` | Both |
| `METAR_MAX_RETRIES` | `2` | Both |
| `METAR_USER_AGENT` | `FogWatch/1.0 (Airport Disruption Intelligence)` | Both |
| `STALE_THRESHOLD_MINUTES` | `90` | Both |
| `SNS_TOPIC_PREFIX` | `FogWatch-` | Both |
| `ALLOWED_ORIGINS` | `https://<your-amplify-domain>` (comma-separated) | API Lambda |
| `BEDROCK_MODEL_ID` | `apac.amazon.nova-micro-v1:0` (APAC inference profile ID) | API Lambda |

Production test mode is always disabled in `config.py` (`test_mode_enabled=False`).

---

## 5. Least-Privilege IAM Roles

### API Lambda Role (`fogwatch-api-role`)
Attach `AWSLambdaBasicExecutionRole` plus an inline policy granting:
- **DynamoDB:** `GetItem`, `PutItem`, `UpdateItem`, `DeleteItem`, `Query` on `FogWatchTrips` and `FogWatchObservations` (including `FogWatchTrips/index/status-nextCheckAt-index`).
- **SNS:** `CreateTopic`, `Subscribe` on `arn:aws:sns:ap-south-1:<ACCOUNT_ID>:FogWatch-*`; `GetSubscriptionAttributes` on `arn:aws:sns:ap-south-1:<ACCOUNT_ID>:FogWatch-*:*` to verify confirmation before recording `CONFIRMED`.
- **Bedrock:** `bedrock:InvokeModel` on the selected APAC Amazon Nova Micro inference profile ARN and underlying foundation model ARN.

### Monitor Lambda Role (`fogwatch-monitor-role`)
Attach `AWSLambdaBasicExecutionRole` plus an inline policy granting:
- **DynamoDB:** `GetItem`, `PutItem`, `UpdateItem`, `Query` on `FogWatchTrips`, `FogWatchTrips/index/status-nextCheckAt-index`, and `FogWatchObservations`.
- **SNS:** `CreateTopic`, `Publish` on `arn:aws:sns:ap-south-1:<ACCOUNT_ID>:FogWatch-*`.
- *(No `DeleteItem`, no `Subscribe`, no Bedrock permissions.)*

---

## 6. API Gateway (HTTP API v2)

- Create HTTP API integrating with `fogwatch-api` Lambda (payload format `2.0`).
- Routes:
  - `GET /health`
  - `GET /airports`
  - `GET /airports/{code}/weather`
  - `GET /airports/{code}/history`
  - `POST /airports/{code}/guidance`
  - `POST /trips`
  - `GET /trips/{id}`
  - `DELETE /trips/{id}`
- Configure **CORS**:
  - Allowed origins: exact Amplify frontend URL (no `*` in production).
  - Allowed methods: `GET`, `POST`, `DELETE`, `OPTIONS`.
  - Allowed headers: `Content-Type`, `X-Manage-Token`.
- Enable throttling (e.g., burst `20`, rate `10` req/sec) on the default stage.

---

## 7. EventBridge Scheduler

- Schedule expression: `rate(15 minutes)`.
- Target: `fogwatch-monitor` Lambda (`fogwatch.monitor_handler.handler`).
- Execution role: trust `scheduler.amazonaws.com`, allow `lambda:InvokeFunction` on the `fogwatch-monitor` Lambda ARN only.

---

## 8. AWS Amplify Frontend

- Connect the GitHub repository; root `amplify.yml` builds `frontend/` using `npm ci && npm run build` and publishes `dist/`.
- Set Amplify environment variable:
  - `VITE_API_BASE_URL` = API Gateway HTTP API invoke URL (no trailing slash, no backend secrets).
- **SPA Rewrite Rule (required for React Router page refresh):**
  - Source address: `</^[^.]+$|\.(?!(css|gif|ico|jpg|js|png|txt|svg|woff|woff2|ttf|map|json)$)([^.]+$)/>` (or Amplify default single-page app rule `/<*>` → `/index.html`, type `200 (Rewrite)`).
