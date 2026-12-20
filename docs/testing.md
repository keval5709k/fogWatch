# FogWatch — Testing Guide

## 1. Backend Unit Tests (Mocked AWS)

Run using the project virtual environment (`backend/.venv`, Python 3.12):

```bash
backend/.venv/bin/python -m unittest discover -s backend/tests -t backend -v
```

*(Using `-t backend` is required so `fogwatch` resolves correctly.)*

Coverage includes:
- `test_config.py` — environment overrides, supported airports, test mode disabled.
- `test_weather.py` — ICAO validation, METAR normalization, HTTP 204/empty/malformed JSON, retries.
- `test_risk_engine.py` — clear/fog/mist/ceiling/gust scoring, caps, missing/stale data, distinct-timestamp trends.
- `test_storage_and_api.py` — DynamoDB pagination, distinct observations, `arrivalAirport`, privacy, token-protected delete, routing.
- `test_ai_guidance.py` — Bedrock Converse mock, malformed/unsafe output rejection, deterministic fallback, disclaimer enforcement.
- `test_notifications.py` — topic reuse, `PENDING_CONFIRMATION` vs `CONFIRMED`, alert comparison formatting, SNS failure preservation.
- `test_monitor_handler.py` — GSI pagination, single fetch/alert per airport, 60-min cooldown & Severe exception, 300s `claimedAt` lease recovery, failure-safe `SENT` marking, conditional trip updates, failure isolation.

## 2. Frontend Production Build

```bash
cd frontend
npm ci
npm run build
```

## 3. Lambda ZIP Packaging Verification

```bash
bash backend/scripts/package_lambdas.sh
unzip -l backend/dist/fogwatch-api.zip
unzip -l backend/dist/fogwatch-monitor.zip
```

Verify `fogwatch/api_handler.py` and `fogwatch/monitor_handler.py` appear under `fogwatch/` at the archive root with no nested `backend/` directory, no `tests/`, no `local_server.py`, and no `.venv/`.

## 4. Local Development Server (Development Only)

`backend/local_server.py` serves dashboard endpoints locally using live METAR data and ephemeral in-memory history. Trip routes intentionally return `501`. It does **not** connect to AWS.

## 5. Phase 9 Local Audit Results (2026-12-19)

- **Backend unit tests (`backend/.venv`):** `44 passed, 0 failed` (0.012s, mocked AWS clients).
- **Frontend production build (`npm run build`):** Passed (`tsc -b && vite build`, 1.20s, 0 errors).
- **Secret scan (Git-tracked files):** Clean (`test_mode_enabled=False` confirmed in `config.py`).
- **API contract parity:** All 8 endpoints in `frontend/src/services/api.ts` match `backend/fogwatch/api_handler.py`.
- **Repo hygiene note:** Previously tracked `frontend/node_modules/`, `frontend/dist/`, and `__pycache__/*.pyc` remain in Git history/index (now ignored by `.gitignore`).

## 6. Not Yet Tested on Live AWS

Live integration in `ap-south-1` remains **NOT YET TESTED** for:
- API Gateway HTTP API v2 & CORS
- DynamoDB tables, GSI (`status-nextCheckAt-index`), and TTL
- Amazon Bedrock Nova Micro APAC inference profile
- SNS Standard topics (`FogWatch-{ICAO}`) & email confirmation
- EventBridge Scheduler (`rate(15 minutes)`)
- AWS Amplify hosting & SPA rewrite rules
