# FogWatch — Airport Disruption Intelligence

FogWatch monitors AviationWeather.gov METAR observations across seven major Indian airports, calculates an explainable deterministic disruption risk score (`0–100`), tracks risk history over time, uses guarded Bedrock explanations when available (with Risk Guidance fallback), and sends SNS email alerts for departure-airport risk escalations.

> **Important:** FogWatch risk scores are METAR-based product heuristics, **not** official aviation operating minima or RVR measurements. Always verify flight status with your airline.

## Supported Airports
`VIDP` (New Delhi) · `VAAH` (Ahmedabad) · `VABB` (Mumbai) · `VOBL` (Bengaluru) · `VOMM` (Chennai) · `VOHS` (Hyderabad) · `VECC` (Kolkata)

## Architecture
- **Frontend (`frontend/`):** React, TypeScript, Vite, Tailwind CSS v4, React Router, Recharts, Lucide React
- **Backend (`backend/fogwatch/`):** Python 3.12, AWS Lambda, `boto3`
- **Weather Source:** AviationWeather.gov METAR JSON API (backend-only)
- **AWS Target (`ap-south-1`):** API Gateway (HTTP API v2), DynamoDB (`FogWatchTrips`, `FogWatchObservations`), SNS Standard topics (`FogWatch-{ICAO}`), EventBridge Scheduler (15-min), Amazon Bedrock (Nova Micro APAC inference profile), Amplify

## Local Development

### Backend Unit Tests (Mocked AWS)
```bash
backend/.venv/bin/python -m unittest discover -s backend/tests -t backend -v
```

### Local Dashboard API Adapter (No AWS)
```bash
backend/.venv/bin/python backend/local_server.py
```
Uses live METAR data and ephemeral in-memory history. Trip routes intentionally return `501` locally.

### Frontend
```bash
cd frontend
cp .env.example .env   # set VITE_API_BASE_URL
npm ci
npm run dev            # or npm run build
```

## Lambda Packaging & Deployment
```bash
bash backend/scripts/package_lambdas.sh
```
Produces flat-root archives for `fogwatch.api_handler.handler` and `fogwatch.monitor_handler.handler`. Full Console deployment steps are in [docs/deployment.md](docs/deployment.md).

## Documentation
- [PROJECT_SPEC.md](PROJECT_SPEC.md) — Architectural specification
- [docs/api.md](docs/api.md) — REST API contracts & privacy rules
- [docs/deployment.md](docs/deployment.md) — AWS Console deployment guide (`ap-south-1`)
- [docs/testing.md](docs/testing.md) — Test commands & live AWS verification checklist
- [IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md) — Phase completion & test status

## Integration Status
- **AWS deployment (`ap-south-1`):** Complete. Production API, Amplify, DynamoDB, SNS confirmation emails, EventBridge monitoring, and protected trip deletion verified.
- **CloudWatch:** Zero reported Lambda errors in the last-hour check. Free Plan: **$180 remaining**.
- **Bedrock:** Blocked by account restrictions; deterministic Risk Guidance fallback works.
- **Passenger UX:** The airport dashboard includes live, data-status-aware “Before You Leave Home” guidance and a direct trip-notification link.
- **Not verified / deferred:** Actual weather-triggered email delivery; shared SNS subscription cleanup remains manual; timeline synchronization, trend verification, and chart spacing are deferred.
