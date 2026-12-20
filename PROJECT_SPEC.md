# FogWatch — Project Specification

> **Event:** WeMakeDevs Winter Hacks  
> **Product:** FogWatch — Airport Disruption Intelligence  
> **Purpose:** Monitor airport weather, compute explainable weather-related disruption risk, track changes over time, and help passengers prepare.

---

## 1. Architecture & Tech Stack

| Layer | Technology / Service |
| :--- | :--- |
| **Frontend** | React, TypeScript, Vite, Tailwind CSS, React Router, Recharts, Lucide React |
| **Backend** | Python 3.12, AWS Lambda, `boto3` |
| **Weather Source** | AviationWeather.gov METAR API (`https://aviationweather.gov/api/data/metar?ids={ICAO}&format=json`) |
| **AWS Services** | API Gateway (HTTP API), DynamoDB, SNS (Standard topics), EventBridge Scheduler, Bedrock, CloudWatch, Amplify |
| **AWS Region** | `ap-south-1` |
| **AI Model** | Amazon Nova Micro via a supported APAC inference profile |

---

## 2. Supported Airports

`VIDP`, `VAAH`, `VABB`, `VOBL`, `VOMM`, `VOHS`, `VECC`

---

## 3. Weather Ingestion & Deterministic Risk Engine

### 3.1 METAR Ingestion Rules
- Requests to `https://aviationweather.gov/api/data/metar?ids={ICAO}&format=json` must be **backend-only**.
- Enforce request timeout, bounded retries, strict response validation, and a descriptive `User-Agent` header.
- **Verified Live METAR Field Mapping:**
  - `observedAt`: Derived from `obsTime` (Unix seconds) and stored as ISO 8601 UTC.
  - `visibility`: Derived from `visib` (statute miles). Convert using `km = visib * 1.609`. If `visib` is a string such as `"10+"`, treat as `>= 16` km. Store in km. Missing visibility = `null` (never `0`).
  - `windSpeed`: Derived from `wspd` (knots).
  - `windGust`: Derived from `wgst` (knots); absent / `null` when no gust is reported.
  - `cloudCeiling`: Derived from `clouds` array using the lowest `BKN` or `OVC` layer. An empty `clouds` array with `CLR` or `NSC` indicates **no ceiling** (not missing data).
  - `weather`: Derived from `wxString` (e.g., `HZ`, `FG`, `BR`). `HZ` scores `5` points.
  - `rawMetar`: Preserved from `rawOb`.

### 3.2 Deterministic Risk Scoring
Risk is computed by a **single shared risk engine** used by both the API and background monitoring:

| Factor | Maximum Points | Notes |
| :--- | :---: | :--- |
| **Visibility** | 45 | METAR visibility only (never RVR) |
| **Weather Phenomena** | 25 | Based on `wxString` (`HZ` = 5 pts) |
| **Cloud Ceiling** | 20 | Lowest `BKN` / `OVC` layer |
| **Wind Gust** | 10 | Based on `wgst` |
| **Total** | **100** | Capped at 100 |

- **Risk Levels:**
  - `0–24`: **Low**
  - `25–49`: **Moderate**
  - `50–74`: **High**
  - `75–100`: **Severe**
- **Data Integrity Rules:**
  - Missing data is **unknown** (`null`), never `0`.
  - Explicitly distinguish `fresh`/`valid`, `stale`, `incomplete`, and `unavailable` observations via `dataStatus`.
  - Trend calculation uses **distinct observation timestamps**.
  - These thresholds are **product heuristics**, not official aviation operating minima.

---

## 4. Database Schema (DynamoDB)

Both tables must enable **TTL** on `expiresAt`.

### 4.1 `FogWatchTrips`
- **Primary Key:** `tripId` (PK)
- **GSI:** `status-nextCheckAt-index` (PK: `status`, SK: `nextCheckAt`)
- **Attributes:**
  - `tripId`
  - `departureAirport`
  - `arrivalAirport`
  - `email`
  - `flightNumber` (optional)
  - `flightDate` (optional)
  - `status`
  - `manageTokenHash` (SHA-256)
  - `snsSubscriptionArn`
  - `snsSubscriptionStatus`
  - `nextCheckAt`
  - `lastAlertLevel`
  - `lastAlertAt`
  - `createdAt`
  - `expiresAt`

### 4.2 `FogWatchObservations`
- **Primary Key:** `airportCode` (PK), `observedAt` (SK)
- **Retention:** 7 days via `expiresAt` TTL
- **Attributes:**
  - `airportCode`
  - `observedAt`
  - `visibility`
  - `weather`
  - `cloudCeiling`
  - `windSpeed`
  - `windGust`
  - `riskScore`
  - `riskLevel`
  - `rawMetar`
  - `dataStatus`
  - `expiresAt`

---

## 5. API Endpoints

| Method | Path | Purpose |
| :--- | :--- | :--- |
| `GET` | `/health` | Service health check |
| `GET` | `/airports` | List supported airports |
| `GET` | `/airports/{code}/weather` | Latest observation & deterministic risk |
| `GET` | `/airports/{code}/history` | Historical observations for risk timeline |
| `POST` | `/airports/{code}/guidance` | AI-generated (or deterministic fallback) explanation |
| `POST` | `/trips` | Create monitored trip & SNS email subscription |
| `GET` | `/trips/{id}` | Retrieve shareable trip status (no public email exposure) |
| `DELETE` | `/trips/{id}` | Protected trip deletion using management token |

**Trip Contract Rules:**
- `POST /trips` and `GET /trips/{id}` must include `arrivalAirport`.
- Validate both `departureAirport` and `arrivalAirport`.
- Never imply destination (`arrivalAirport`) weather is monitored.
- All endpoints and JSON contracts must remain consistent across backend and frontend.

---

## 6. AI Guidance (Amazon Bedrock)

- Model: **Amazon Nova Micro** via a supported APAC inference profile in `ap-south-1`.
- Role: Explain **deterministic results only** (never predict actual flight movements or override risk scores).
- Validate structured JSON output from Bedrock.
- Fall back cleanly to deterministic guidance if Bedrock fails or returns invalid JSON.

---

## 7. Notifications & Background Monitoring

### 7.1 SNS Topics & Alerting
- Airport-specific SNS Standard topics named `FogWatch-{ICAO}`.
- Email subscription confirmation is required.
- Alert messages must compare **previous and current distinct observations**, showing actual changes when available (e.g., `risk 38 to 58`, `visibility 3.8 km to 1.4 km`).
- Deduplicate notifications and enforce a **60-minute cooldown**, with a defined **severe escalation exception**.
- **Never** send emails for failed or stale weather retrieval.

### 7.2 Scheduled Monitoring
- **EventBridge Scheduler** triggers every **15 minutes**.
- Query due active trips via `status-nextCheckAt-index` (with full pagination).
- Group due trips by `departureAirport` and fetch **one METAR per airport**.
- Calculate risk via the shared risk engine, persist new observations, and publish meaningful alerts.
- Use conditional writes / idempotency guards to prevent duplicate alerts.

---

## 8. Frontend Requirements

The **historical risk timeline** is the centerpiece of the main airport dashboard.

- **Pages & Features:**
  - Landing page and airport selection
  - Airport weather dashboard
  - Large historical risk timeline (Recharts)
  - Risk score, category, and trend
  - Weather measurements and data freshness indicators
  - Bedrock explanation panel
  - Trip creation form (`departureAirport`, `arrivalAirport`, `email`, optional `flightNumber` and `flightDate`)
  - Shareable trip status page
  - Explicit `loading`, `stale`, `error`, and `unavailable` UI states
- **Data Honesty:** Never display fake or placeholder data as live weather.

---

## 9. Security & Engineering Standards

### 9.1 Security
- Least-privilege IAM roles and policies
- Strict input validation on all endpoints
- Cryptographically secure random `tripId` and management tokens
- Store only SHA-256 hashes of management tokens (`manageTokenHash`)
- Protected `DELETE /trips/{id}` verification
- No public exposure of user email addresses (e.g., on `GET /trips/{id}`)
- API Gateway throttling and strict CORS
- No secrets or AWS credentials in frontend code or source control

### 9.2 Engineering Rules
- Minimal dependencies and maintainable code
- No unnecessary abstraction, boilerplate, duplicate functions, or competing implementations
- Shared risk engine for API and background monitoring
- Unit tests with mocked AWS clients
- Environment-driven configuration
- Production test mode disabled


<!-- Trip deletion does not automatically unsubscribe passengers from SNS. Record this in the final project documentation. -->