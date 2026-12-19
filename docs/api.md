# FogWatch — REST API Contract

Base URL is configured on the frontend via `VITE_API_BASE_URL`.

## Endpoints

| Method | Path | Success | Errors | Notes |
| :--- | :--- | :---: | :---: | :--- |
| `GET` | `/health` | `200` | — | Returns `{ status: "ok", airports: [...] }` |
| `GET` | `/airports` | `200` | — | Returns `{ airports: [{ code, name, city }] }` |
| `GET` | `/airports/{code}/weather` | `200` | `400`, `503` | Live METAR + deterministic risk, trend, confidence, `dataStatus` |
| `GET` | `/airports/{code}/history` | `200` | `400` | Returns `{ airportCode, observations: [...] }` (up to 48) |
| `POST` | `/airports/{code}/guidance` | `200` | `400`, `503` | Bedrock Nova Micro explanation (or deterministic fallback); ignores client risk scores |
| `POST` | `/trips` | `201` | `400`, `500` | Creates trip, returns `trip`, one-time `manageToken`, `notificationStatus`, `notificationMessage` |
| `GET` | `/trips/{id}` | `200` | `404` | Public shareable trip (never returns `email`, `manageToken`, `manageTokenHash`, or SNS details) |
| `DELETE` | `/trips/{id}` | `200` | `401`, `403`, `404` | Requires `X-Manage-Token` header matching stored SHA-256 `manageTokenHash` |

## Supported Airports
`VIDP`, `VAAH`, `VABB`, `VOBL`, `VOMM`, `VOHS`, `VECC`.

## Privacy & Validation Rules
- Both `departureAirport` and `arrivalAirport` are validated on `POST /trips` and returned on `GET /trips/{id}`.
- Destination (`arrivalAirport`) weather is **not** monitored.
- `manageToken` is returned **once** on `POST /trips` and stored only as a SHA-256 hash.
- On SNS failure during `POST /trips`, the trip is preserved and HTTP `201` is returned with `notificationStatus: "FAILED"` and a generic error message (never leaking email or ARN).
