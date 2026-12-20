# FogWatch — Antigravity Phase Prompts

Track and store the full prompts for Phases 0–9. Each phase is marked completed once finished and handed off per [HANDOFF.md](file:///Users/kevalchorada/Desktop/fogWatch/HANDOFF.md).

---

Phase 0 — Establish the project specification
**Status:** Completed

# FogWatch — Project Specification

You are the senior full-stack engineer implementing FogWatch for WeMakeDevs Winter Hacks.

First establish a concise, authoritative PROJECT_SPEC.md. Do not implement the application yet.

## Product

FogWatch — Airport Disruption Intelligence.
Monitor airport weather, calculate explainable weather-related risk, track changes and help passengers prepare.

## Stack

- Frontend: React, TypeScript, Vite, Tailwind CSS, React Router, Recharts, Lucide React.
- Backend: Python 3.12, AWS Lambda, boto3.
- Weather: AviationWeather.gov METAR API.
- AWS: API Gateway HTTP API, DynamoDB, SNS, EventBridge Scheduler, Bedrock, CloudWatch, Amplify.
- Region: ap-south-1.
- AI: Amazon Nova Micro through a supported APAC inference profile.

## Airports

VIDP, VAAH, VABB, VOBL, VOMM, VOHS, VECC.

## Weather and risk

Use:
[https://aviationweather.gov/api/data/metar?ids={ICAO}&format=json](https://aviationweather.gov/api/data/metar?ids={ICAO}\&format=json)

Backend-only requests. Add timeout, bounded retry, response validation and descriptive User-Agent.

Implement deterministic risk:

- Visibility: maximum 45.
- Weather phenomena: maximum 25.
- Cloud ceiling: maximum 20.
- Wind gust: maximum 10.
- Total capped at 100.

Levels: 0–24 Low, 25–49 Moderate, 50–74 High, 75–100 Severe.

Missing data is unknown, never zero. Distinguish stale, incomplete and unavailable observations. METAR visibility is never RVR. Trend uses distinct observation timestamps. These thresholds are product heuristics, not aviation operating minima.

## Database

FogWatchTrips:

- tripId (PK)
- departureAirport
- arrivalAirport
- email
- flightNumber
- flightDate
- status
- manageTokenHash
- snsSubscriptionArn
- snsSubscriptionStatus
- nextCheckAt
- lastAlertLevel
- lastAlertAt
- createdAt
- expiresAt

GSI: status-nextCheckAt-index.

FogWatchObservations:

- airportCode (PK)
- observedAt (SK)
- visibility
- weather
- cloudCeiling
- windSpeed
- windGust
- riskScore
- riskLevel
- rawMetar
- dataStatus
- expiresAt

Enable TTL using expiresAt. Seven-day observation retention.

## API

GET /health
GET /airports
GET /airports/{code}/weather
GET /airports/{code}/history
POST /airports/{code}/guidance
POST /trips
GET /trips/{id}
DELETE /trips/{id}

Trip creation and retrieval must include arrivalAirport. Validate both airports. Do not imply destination weather is monitored.

## AI

Bedrock explains deterministic results only. Validate structured JSON. Fall back to deterministic guidance. Never predict actual flight movements or override risk scores.

## Notifications

Airport-specific SNS Standard topics named FogWatch-{ICAO}.
Email subscription confirmation required.
Alert messages must compare previous and current distinct observations, showing actual changes when available, e.g. risk 38 to 58 and visibility 3.8 km to 1.4 km.
Deduplicate notifications and enforce a 60-minute cooldown, with a defined severe escalation exception.
Never send emails for failed or stale weather retrieval.

## Background monitoring

EventBridge every 15 minutes.
Query due active trips through the GSI, paginate, group by departureAirport, fetch one METAR per airport, calculate risk, persist new observations and publish meaningful alerts.
Use conditional writes/idempotency to prevent duplicate alerts.

## Frontend

The risk timeline is the centerpiece of the main airport dashboard.
Include:

- Landing page and airport selection.
- Airport weather dashboard.
- Large historical risk timeline.
- Risk score, category and trend.
- Weather measurements and freshness.
- Bedrock explanation.
- Trip form with departureAirport, arrivalAirport, email, optional flightNumber and flightDate.
- Shareable trip page.
- Loading, stale, error and unavailable states.

Never display fake data as live weather.

## Security

Least-privilege IAM, validated inputs, secure random trip IDs and management tokens, SHA-256 token hashes, protected deletion, no public email exposure, API throttling, strict CORS and no secrets in Git.

## Engineering rules

- Minimal dependencies and maintainable code.
- No unnecessary abstraction or boilerplate.
- No duplicate functions or competing implementations.
- Shared risk engine for API and monitoring.
- Unit tests with mocked AWS clients.
- Environment-driven configuration.
- No AWS credentials in frontend or source control.
- Production test mode disabled.
- All endpoints and JSON contracts must remain consistent.

Create PROJECT_SPEC.md containing this specification in a concise, organized form. Also create a short IMPLEMENTATION_STATUS.md to track completed phases, test results and known blockers.

Do not generate application code, frontend components, backend files or AWS infrastructure yet.

Confirm completion briefly.


Phase 1 — Project foundation and frontend shell
**Status:** Completed
Frontend foundation

Read PROJECT_SPEC.md and IMPLEMENTATION_STATUS.md.

Implement Phase 1 only: project foundation.

Create a minimal monorepo:
- frontend/: React + TypeScript + Vite + Tailwind.
- backend/: Python package structure.
- backend/tests/: test structure.
- docs/: concise documentation.

Frontend:
- Install only required dependencies: React Router, Recharts and Lucide React alongside the standard Vite/React/Tailwind stack.
- Configure routing.
- Create reusable layout and design tokens.
- Build a polished responsive FogWatch landing/dashboard shell.
- Establish a dark navy aviation SaaS design.
- Make the risk timeline the largest visual element of the dashboard layout.
- Create typed API service using VITE_API_BASE_URL.
- Add .env.example.
- Implement loading, error and unavailable states.
- Do not create fabricated live weather or pretend the API works.

Backend:
- Create the fogwatch Python package and minimal requirements.txt.
- Add configuration loading from environment variables.
- Do not implement business logic yet.

Keep files minimal. Do not generate placeholder components or unused abstractions.

Run npm install and npm run build. Fix errors.

Update IMPLEMENTATION_STATUS.md with completed work and exact next phase. Report only changed files, dependencies and test result.

Phase 2 — Weather provider and deterministic risk engine
**Status:** Completed
Core backend
 Highest technical priority

 Read PROJECT_SPEC.md and inspect the existing backend. Implement Phase 2 only.

Build:
- config.py
- weather.py
- risk_engine.py
- validators.py
- unit tests and fixtures.

Weather:
Use AviationWeather.gov METAR JSON endpoint specified in PROJECT_SPEC.md.
Use Python standard library HTTP requests.
Add descriptive User-Agent, 10-second timeout, bounded retry and response validation.
Normalize supported airport METAR fields into one internal schema.
Handle empty responses, HTTP 204, malformed JSON, missing fields and network failures.
Preserve raw METAR and observation timestamp.

Support only the seven specified ICAO airports.

Risk:
Implement the exact deterministic scoring rules in PROJECT_SPEC.md.
Cap each category at its specified maximum and total at 100.
Do not double-count phenomena.
Missing measurements remain unknown.
Calculate freshness and confidence.
Calculate trends only from distinct observations.

Do not use Bedrock in this phase.
Do not add flight-status prediction.

Tests:
- Clear weather.
- Visibility thresholds.
- FG and mist.
- Low ceiling.
- Strong gust.
- Combined score and cap.
- Missing visibility.
- Missing cloud/wind.
- Invalid airport.
- Empty METAR.
- Stale observation.
- Duplicate timestamp.

Use unittest and no AWS credentials. Run all tests, fix failures, update IMPLEMENTATION_STATUS.md. Do not modify frontend.

Phase 3 — DynamoDB storage and REST API
**Status:** Completed
Backend API

Read PROJECT_SPEC.md and inspect existing code. Implement Phase 3 only.

Implement:
- storage.py
- api_handler.py
- requirements.txt updates only if needed.
- API and storage tests.

Use boto3 DynamoDB with FogWatchTrips and FogWatchObservations exactly as specified.

Implement these routes:
GET /health
GET /airports
GET /airports/{code}/weather
GET /airports/{code}/history
POST /trips
GET /trips/{id}
DELETE /trips/{id}

POST /airports/{code}/guidance will be added in Phase 4.

Requirements:
1. Reuse weather.py and risk_engine.py; no duplicate logic.
2. Validate all inputs and both departureAirport and arrivalAirport.
3. Include arrivalAirport in stored trip and all appropriate trip responses.
4. Generate UUIDs and cryptographically random management tokens.
5. Store only SHA-256 token hashes.
6. Return the management token once at trip creation; never expose it through GET.
7. Require X-Manage-Token for deletion.
8. Never expose passenger email in public trip retrieval.
9. Use GSI queries and DynamoDB pagination.
10. Save only distinct observations.
11. Return clear stale/incomplete/unavailable states.
12. Use proper HTTP status codes and JSON responses.
13. Avoid logging emails and secrets.
14. Use environment configuration, never hardcode table names.

Create only the necessary tests using mocked boto3 clients. Test trip creation, arrivalAirport persistence, public privacy, deletion authorization, pagination, weather failures and API routing.

Do not implement Bedrock, SNS or monitoring yet. Run tests, update status and report the exact deployment environment variables.

Phase 4 — Bedrock AI guidance
**Status:** Completed
AI integration

Read PROJECT_SPEC.md and inspect existing backend. Implement Phase 4 only.

Integrate Amazon Bedrock into ai_guidance.py using boto3 bedrock-runtime Converse API.

Use BEDROCK_MODEL_ID from environment configuration. It will contain the selected APAC inference profile ID.

Implement POST /airports/{code}/guidance.

Input must come from the actual backend weather and deterministic risk result. Do not accept a client-supplied risk score as authoritative.

Requirements:
- Concise structured JSON output.
- Summary, reasons, recommendations and disclaimer.
- Strict prompt preventing invented observations or flight-status claims.
- Never override deterministic risk.
- Never confuse METAR visibility with RVR.
- Mention stale/incomplete data.
- Bounded response tokens and sensible timeout.
- Handle throttling, timeout and model errors.
- Validate model output.
- Provide deterministic fallback guidance.
- Never send email, trip tokens or unrelated personal data to Bedrock.

Add mocked tests for valid response, malformed response, Bedrock failure and fallback.

Do not change the risk engine or frontend. Update IMPLEMENTATION_STATUS.md and report the exact model environment variable required.

Phase 5 — SNS email alerts and trip subscription
**Status:** Completed
Notifications

Read PROJECT_SPEC.md and inspect existing backend. Implement Phase 5 only.

Implement notifications.py and integrate SNS with POST /trips.

Use one Standard SNS topic per departure airport: FogWatch-{ICAO}.

Requirements:
1. Create or reuse airport topics.
2. Subscribe trip email to its departure airport topic.
3. Store subscription state safely.
4. Treat pending confirmation as pending, never confirmed.
5. Provide a clear API response indicating pending confirmation.
6. Do not expose email or subscription details publicly.
7. Never send management tokens to SNS messages.
8. Implement structured airport weather alert messages.
9. Include previous and current risk scores.
10. Include visibility changes when both measurements exist.
11. Example: "Risk increased from 38 to 58. Visibility fell from 3.8 km to 1.4 km."
12. Omit unavailable comparisons instead of inventing them.
13. Include airport, observation timestamp, current risk and official flight-status disclaimer.

Important: Airport topic subscribers receive the same airport-level alert. Do not claim these alerts contain verified flight-specific status.

Prepare notification functions for the monitoring worker. Do not implement the scheduler worker yet.

Add mocked SNS tests for topic creation, subscription, pending confirmation and message formatting. Do not require real AWS credentials.

Update IMPLEMENTATION_STATUS.md.

Phase 6 — EventBridge background monitoring
**Status:** Completed
Critical integration
This phase turns FogWatch into an actual monitoring application. Pay special attention to idempotency.

Read PROJECT_SPEC.md and inspect all existing backend modules. Implement Phase 6 only.

Implement monitor_handler.py using the existing weather, risk, storage and notification modules.

Worker:
1. Query active due trips using status-nextCheckAt GSI.
2. Paginate all results.
3. Group trips by departureAirport.
4. Fetch one METAR per airport per execution.
5. Calculate risk using the shared risk engine.
6. Store only distinct observations.
7. Compare the latest observation against the previous distinct observation.
8. Detect meaningful escalation: crossing into High/Severe or an increase of at least 15 points.
9. Apply 60-minute cooldown, with an explicit Severe escalation exception.
10. Never alert for stale, missing or failed observations.
11. Update nextCheckAt for successfully processed trips.
12. Continue processing other airports after individual failures.

Alert content must describe actual changes:
- Previous risk -> current risk.
- Previous visibility -> current visibility, if both exist.
- Direction of change.
- Observation time.
- Airport name and ICAO code.
- Passenger guidance and flight-status disclaimer.

Idempotency is mandatory:
- Use a conditional DynamoDB write/update keyed by airport and METAR observation timestamp to prevent duplicate notification publication.
- Persist notification state before publishing or use an explicit recoverable delivery-state design.
- Handle Lambda retries and concurrent invocations.
- Do not send one duplicate alert per passenger when using a shared airport topic.

Keep the existing two-table schema. If an additional state item is required, document its key design within FogWatchObservations.

Create tests for multiple trips at one airport, pagination, repeated observations, duplicate Lambda invocation, cooldown, Severe escalation, failed weather, SNS failure and nextCheckAt updates.

No new AWS services or unnecessary dependencies. Update IMPLEMENTATION_STATUS.md and report any remaining delivery limitations.

Phase 7 — Complete frontend and API integration
**Status:** Completed
Main product development
This is where we spend more design effort. The dashboard must look like a real aviation intelligence product.

Read PROJECT_SPEC.md and inspect the existing frontend and API contract. Implement Phase 7 only.

Complete FogWatch frontend using existing components and dependencies.

Pages:
1. Landing page.
2. Airport dashboard.
3. Trip creation.
4. Shareable trip details.
5. Not-found page.

Main dashboard priority:
The historical risk timeline is the centerpiece. Give it the strongest visual hierarchy and largest content area.

Dashboard must show:
- Airport selector.
- Current risk score and category.
- Historical risk timeline from DynamoDB.
- Improving/stable/deteriorating trend.
- Latest observation timestamp and freshness.
- Visibility, weather, ceiling, wind and gust.
- Risk breakdown by contributing factors.
- Bedrock explanation.
- Clear official flight-status disclaimer.

Trip form:
- Departure airport.
- Arrival airport.
- Email.
- Optional flight number.
- Flight date.

Both airports must be validated against supported airport data.
Store and display arrivalAirport in trip details, but do not imply destination weather is monitored.

Trip page:
- Shareable trip URL.
- Departure and arrival.
- Flight details where available.
- Departure airport risk.
- Weather history.
- Notification subscription state.
- Never expose passenger email or management token.

Design:
Premium dark aviation SaaS.
Responsive desktop and mobile.
Use Recharts and Lucide React already installed.
Strong typography, spacing, restrained animations and accessible controls.

Integration:
Use actual backend routes and exact response types.
No mock data in production.
No hardcoded weather.
Show explicit stale, unavailable, loading and API error states.
Do not store management tokens in public URLs or expose them in shareable pages.
Keep management credentials only in an appropriate private client flow if needed.

Run npm run build and fix all TypeScript and build errors. Do not modify backend business logic. Update IMPLEMENTATION_STATUS.md.

Phase 8 — Deployment preparation
**Status:** Completed
AWS deployment readiness
This phase generates the files needed to deploy without unnecessarily generating AWS infrastructure code that we will create through the Console.


Read PROJECT_SPEC.md and inspect the complete repository. Implement Phase 8 only: deployment preparation.

Prepare:
1. Production-ready Lambda ZIP packaging instructions or scripts.
2. Correct Python package/import layout for both Lambda handlers.
3. requirements.txt with only required dependencies.
4. Root .gitignore.
5. frontend/.env.example.
6. backend environment-variable documentation.
7. amplify.yml for the frontend directory.
8. docs/deployment.md.
9. docs/api.md.
10. docs/testing.md.

Requirements:
- API Lambda handler: fogwatch.api_handler.handler.
- Monitor Lambda handler: fogwatch.monitor_handler.handler.
- No nested ZIP directory mistakes.
- No AWS credentials or secrets in files.
- No backend secrets in Vite environment variables.
- No production test mode.
- Build frontend using npm ci and npm run build.
- Ensure React Router routes work on Amplify page refresh.
- Document API Gateway CORS requirements.
- Document IAM permissions separately for API and monitor roles.
- Document exact Lambda environment variables.
- Document EventBridge target and execution-role requirements.
- Document Bedrock inference profile configuration.
- Document DynamoDB GSI and TTL configuration.
- Document SNS topic and subscription setup.

Do not create AWS resources, use Terraform or add CloudFormation unless already required by the existing implementation.

Run frontend production build and all backend tests. Fix failures and update IMPLEMENTATION_STATUS.md.

Phase 9 — Final integration audit and submission polish
**Status:** Completed (Production verified in `ap-south-1`; Bedrock restricted)

Production API, Amplify, DynamoDB, SNS confirmation emails, EventBridge monitoring, and protected trip deletion were verified; CloudWatch reported zero Lambda errors in the last-hour check, and $180 remains on the Free Plan. Bedrock is account-restricted, so Risk Guidance fallback is active. Actual weather-triggered email delivery remains unverified; shared SNS cleanup is manual; timeline synchronization, trend verification, and chart spacing are deferred.

Submission UX update: the dashboard now provides live, data-status-aware leave-home guidance and a direct trip-notification CTA.

Final quality gate
This should not become another feature-generation phase.

Perform the final FogWatch integration audit using PROJECT_SPEC.md and IMPLEMENTATION_STATUS.md.

Do not add features or redesign working modules.

Inspect the entire repository and verify:

BACKEND:
- METAR parsing and validation.
- Deterministic risk calculations.
- Missing and stale data.
- Distinct observation handling.
- DynamoDB keys and GSI queries.
- arrivalAirport persistence and responses.
- API route and JSON consistency.
- Bedrock cannot override risk.
- SNS subscription confirmation.
- Previous/current observation comparisons in email.
- Alert cooldown and idempotency.
- Monitor pagination and grouping.
- Secure management-token handling.
- No email/token exposure.

FRONTEND:
- Every endpoint matches backend.
- Risk timeline is the main visual focus.
- arrivalAirport appears in the trip form and details.
- No fake live data.
- No broken navigation.
- Responsive design.
- Loading and error states.
- No exposed credentials.

DEPLOYMENT:
- Correct Lambda handler paths.
- Correct ZIP structure.
- Required environment variables documented.
- Amplify build configuration correct.
- CORS and API URL documented.
- IAM policies documented.

TESTS:
- Run all backend unit tests.
- Run frontend production build.
- Add or repair only essential tests.
- Do not claim AWS integration passed unless actually tested against AWS.

SECURITY:
- Scan Git-tracked files for secrets.
- Verify management token hashing.
- Verify public trip privacy.
- Verify test endpoints disabled in production.

Fix confirmed defects only. Do not generate duplicate files or unnecessary abstractions.

Finally update README.md, IMPLEMENTATION_STATUS.md and docs/testing.md.

Produce a concise report with:
1. Passed checks.
2. Failed checks.
3. Exact outstanding AWS Console actions.
4. Known limitations.
5. Exact demo-ready features.

Never mark an untested integration as working.
