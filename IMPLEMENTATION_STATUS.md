# FogWatch — Implementation Status

**Last Updated:** 2026-12-19
**Current Phase:** Final hackathon submission patch
**Next Action:** Verify actual weather-triggered email delivery; manually clean shared SNS subscriptions.

---

## Phase Progress

| Phase | Description | Status | Notes |
| :--- | :--- | :--- | :--- |
| **Phase 0** | Establish the project specification (`PROJECT_SPEC.md`) | **Done** | Specification established |
| **Phase 1** | Project foundation and frontend shell | **Done** | Monorepo, routing, dark navy UI shell, typed API client |
| **Phase 2** | Weather provider and deterministic risk engine | **Done** | `config.py`, `validators.py`, `weather.py`, `risk_engine.py` |
| **Phase 3** | DynamoDB storage and REST API | **Done (Production verified)** | DynamoDB, production API, and protected trip deletion verified in `ap-south-1` |
| **Phase 4** | Bedrock AI guidance | **Fallback verified** | Bedrock blocked by account restrictions; deterministic Risk Guidance fallback works |
| **Phase 5** | SNS email alerts and trip subscription | **Partially verified** | SNS confirmation emails verified; weather-triggered delivery remains unverified; shared subscription cleanup is manual |
| **Phase 6** | EventBridge background monitoring | **Done (Production verified)** | EventBridge monitoring verified in `ap-south-1` |
| **Phase 7** | Complete frontend and API integration | **Done** | Committed (`0846f10`); 5 pages, Risk Timeline centerpiece, local smoke tests passed |
| **Phase 8** | Deployment preparation | **Done** | Committed (`aa93c32`); Lambda ZIP script, `amplify.yml`, `.gitignore`, `docs/` |
| **Phase 9** | Final integration audit and submission polish | **Done** | Production API, Amplify, DynamoDB, SNS confirmation, EventBridge, and protected deletion verified |
| **Submission UX** | Passenger leave-home guidance | **Done** | Live, data-status-aware recommendation and trip-notification CTA added without changing the timeline focus |

---

## Test Results

- **Mocked Backend Unit Tests:** `backend/.venv/bin/python -m unittest discover -s backend/tests -t backend -v` — **45 passed, 0 failed** (0.019s).
- **Frontend Production Build:** `cd frontend && npm run build` (`tsc -b && vite build`) — **Passed** (1.23s, 0 errors; existing chunk-size warning).
- **Lambda Packaging:** `bash backend/scripts/package_lambdas.sh` — **Passed** (API and monitor ZIPs rebuilt).
- **Secret Scan (Git-tracked files):** **Clean** (`test_mode_enabled=False` confirmed).
- **CloudWatch:** Zero reported Lambda errors in the last-hour check. Free Plan: **$180 remaining**.

---

## Known Limitations & Hygiene Notes

- AWS deployment is complete in `ap-south-1`: production API, Amplify, DynamoDB, SNS confirmation emails, EventBridge monitoring, and protected trip deletion were verified.
- Bedrock is blocked by account restrictions; deterministic Risk Guidance fallback works.
- Actual weather-triggered email delivery remains unverified. Shared SNS subscription cleanup is manual.
- Timeline synchronization, trend verification, and chart spacing are deferred.
- Previously committed `frontend/node_modules/`, `frontend/dist/`, and `__pycache__/*.pyc` files are still tracked in the Git index (now ignored by `.gitignore`; safe to untrack later with `git rm -r --cached`).
- **Delivery boundary:** Conditional `ALERT#{ICAO}` claims use a 300s `claimedAt` lease; a crash after SNS accepts a message but before `SENT` is written can allow a duplicate delivery on lease expiry (at-least-once boundary).
