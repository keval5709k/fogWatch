# FogWatch — Implementation Status

**Last Updated:** 2026-12-17  
**Current Phase:** Phase 5 — SNS email alerts and trip subscription (Completed locally with mocked SNS)
**Next Phase:** Phase 6 — EventBridge background monitoring

---

## Phase Progress

| Phase | Description | Status | Notes |
| :--- | :--- | :--- | :--- |
| **Phase 0** | Establish the project specification (`PROJECT_SPEC.md`) | **Done** | Specification established |
| **Phase 1** | Project foundation and frontend shell | **Done** | Monorepo, routing, dark navy UI shell, typed API client |
| **Phase 2** | Weather provider and deterministic risk engine | **Done** | `config.py`, `validators.py`, `weather.py`, `risk_engine.py` |
| **Phase 3** | DynamoDB storage and REST API | **Done (Mocked)** | `storage.py`, `api_handler.py`, mocked `boto3` tests; real AWS DynamoDB **NOT YET TESTED** |
| **Phase 4** | Bedrock AI guidance | **Done (Mocked)** | `ai_guidance.py`, `POST /airports/{code}/guidance`; real AWS Bedrock **NOT YET TESTED** |
| **Phase 5** | SNS email alerts and trip subscription | **Done (Mocked)** | `notifications.py`, `POST /trips` SNS subscription, alert formatter; real AWS SNS **NOT YET TESTED** |
| **Phase 6** | EventBridge background monitoring | Pending | — |
| **Phase 7** | Complete frontend and API integration | Pending | — |
| **Phase 8** | Deployment preparation | Pending | — |
| **Phase 9** | Final integration audit and submission polish | Pending | — |

---

## Test Results

- **Mocked Backend Unit Tests:** `python3 -m unittest discover -s backend/tests -t backend -v` — **35 passed, 0 failed** (`test_config.py`, `test_weather.py`, `test_risk_engine.py`, `test_storage_and_api.py`, `test_ai_guidance.py`, `test_notifications.py`).
- **Actual AWS Integration (DynamoDB, Bedrock, SNS):** **NOT YET TESTED**.
- **Frontend Build:** `cd frontend && npm run build` — **Passed** (Phase 1; untouched in Phases 2–5).

---

## Deployment Environment Variables

- Phase 3: `AWS_REGION`, `TRIPS_TABLE_NAME`, `OBSERVATIONS_TABLE_NAME`, `METAR_API_URL`, `METAR_TIMEOUT_SECONDS`, `METAR_MAX_RETRIES`, `METAR_USER_AGENT`, `STALE_THRESHOLD_MINUTES`, `ALLOWED_ORIGINS`
- Phase 4: `BEDROCK_MODEL_ID` (supported APAC inference profile ID for Amazon Nova Micro in `ap-south-1`)
- Phase 5: `SNS_TOPIC_PREFIX` (`FogWatch-`)

---

## Known Blockers

- Real AWS DynamoDB, Bedrock, and SNS integrations in `ap-south-1` are **NOT YET TESTED**.
