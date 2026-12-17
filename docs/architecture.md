# FogWatch Architecture

## Monorepo Layout
- `frontend/` — React, TypeScript, Vite, Tailwind CSS, React Router, Recharts, Lucide React.
- `backend/` — Python 3.12 `fogwatch` package for AWS Lambda handlers and shared risk engine.
- `backend/tests/` — `unittest` suite using mocked AWS clients.
- `docs/` — Architecture, API, testing, and deployment documentation.

## Core Principles
- Deterministic weather risk scoring (`0–100`) shared by API and EventBridge monitor.
- Backend-only METAR ingestion from AviationWeather.gov.
- Amazon Nova Micro (Bedrock) explains deterministic results without overriding scores.
- No fake live weather data in the frontend.
