"""AWS Lambda API Gateway HTTP API v2 handler for FogWatch."""

import json
import re
from typing import Any, Optional

from fogwatch.ai_guidance import generate_guidance
from fogwatch.config import SUPPORTED_AIRPORTS, Config, load_config
from fogwatch.notifications import subscribe_trip_email
from fogwatch.risk_engine import assess_risk, calculate_trend
from fogwatch.storage import FogWatchStorage
from fogwatch.validators import validate_airport_code, validate_trip_payload
from fogwatch.weather import WeatherFetchError, fetch_metar

_AIRPORT_WEATHER_RE = re.compile(r"^/airports/([^/]+)/weather$")
_AIRPORT_HISTORY_RE = re.compile(r"^/airports/([^/]+)/history$")
_AIRPORT_GUIDANCE_RE = re.compile(r"^/airports/([^/]+)/guidance$")
_TRIP_ID_RE = re.compile(r"^/trips/([^/]+)$")

AIRPORT_METADATA: tuple[dict[str, str], ...] = (
    {"code": "VIDP", "name": "Indira Gandhi International", "city": "New Delhi"},
    {"code": "VAAH", "name": "Sardar Vallabhbhai Patel International", "city": "Ahmedabad"},
    {"code": "VABB", "name": "Chhatrapati Shivaji Maharaj International", "city": "Mumbai"},
    {"code": "VOBL", "name": "Kempegowda International", "city": "Bengaluru"},
    {"code": "VOMM", "name": "Chennai International", "city": "Chennai"},
    {"code": "VOHS", "name": "Rajiv Gandhi International", "city": "Hyderabad"},
    {"code": "VECC", "name": "Netaji Subhas Chandra Bose International", "city": "Kolkata"},
)


def _cors_headers(config: Config, origin: Optional[str]) -> dict[str, str]:
    headers = {
        "Content-Type": "application/json",
        "Access-Control-Allow-Methods": "GET,POST,DELETE,OPTIONS",
        "Access-Control-Allow-Headers": "Content-Type,X-Manage-Token",
    }
    if origin and origin in config.allowed_origins:
        headers["Access-Control-Allow-Origin"] = origin
    elif len(config.allowed_origins) == 1:
        headers["Access-Control-Allow-Origin"] = config.allowed_origins[0]
    return headers


def _response(
    status_code: int,
    body: dict[str, Any],
    config: Config,
    origin: Optional[str] = None,
) -> dict[str, Any]:
    return {
        "statusCode": status_code,
        "headers": _cors_headers(config, origin),
        "body": json.dumps(body),
    }


def _get_header(headers: dict[str, Any], name: str) -> Optional[str]:
    target = name.lower()
    for key, value in headers.items():
        if key.lower() == target and isinstance(value, str):
            return value.strip()
    return None


def handler(
    event: dict[str, Any],
    context: Any = None,
    storage: Optional[FogWatchStorage] = None,
    config: Optional[Config] = None,
    bedrock_client: Optional[Any] = None,
    sns_client: Optional[Any] = None,
) -> dict[str, Any]:
    """Handle API Gateway HTTP API v2 requests."""
    cfg = config or load_config()
    headers = event.get("headers") or {}
    origin = _get_header(headers, "origin")

    method = (
        event.get("requestContext", {}).get("http", {}).get("method")
        or event.get("httpMethod")
        or "GET"
    ).upper()
    path = event.get("rawPath") or event.get("path") or "/"

    if method == "OPTIONS":
        return _response(204, {}, cfg, origin)

    if method == "GET" and path == "/health":
        return _response(200, {"status": "ok", "airports": list(SUPPORTED_AIRPORTS)}, cfg, origin)

    if method == "GET" and path == "/airports":
        return _response(200, {"airports": list(AIRPORT_METADATA)}, cfg, origin)

    repo = storage or FogWatchStorage(config=cfg)

    weather_match = _AIRPORT_WEATHER_RE.match(path)
    if method == "GET" and weather_match:
        try:
            code = validate_airport_code(weather_match.group(1))
        except ValueError as exc:
            return _response(400, {"error": str(exc)}, cfg, origin)

        try:
            metar = fetch_metar(code, cfg)
        except WeatherFetchError as exc:
            return _response(
                503,
                {
                    "airportCode": code,
                    "observedAt": None,
                    "visibility": None,
                    "weather": None,
                    "cloudCeiling": None,
                    "windSpeed": None,
                    "windGust": None,
                    "riskScore": None,
                    "riskLevel": None,
                    "trend": "unknown",
                    "rawMetar": None,
                    "dataStatus": "unavailable",
                    "error": str(exc),
                },
                cfg,
                origin,
            )

        risk = assess_risk(metar, stale_threshold_minutes=cfg.stale_threshold_minutes)
        repo.save_distinct_observation(metar, risk)
        history = repo.get_airport_history(code, limit=10)
        trend = calculate_trend(
            (obs.get("observedAt", ""), obs.get("riskScore")) for obs in history
        )

        return _response(
            200,
            {
                "airportCode": code,
                "observedAt": metar.observed_at,
                "visibility": metar.visibility_km,
                "weather": metar.weather,
                "cloudCeiling": metar.cloud_ceiling_ft,
                "windSpeed": metar.wind_speed_kt,
                "windGust": metar.wind_gust_kt,
                "riskScore": risk.risk_score,
                "riskLevel": risk.risk_level,
                "trend": trend,
                "confidence": risk.confidence,
                "rawMetar": metar.raw_metar,
                "dataStatus": risk.data_status,
            },
            cfg,
            origin,
        )

    history_match = _AIRPORT_HISTORY_RE.match(path)
    if method == "GET" and history_match:
        try:
            code = validate_airport_code(history_match.group(1))
        except ValueError as exc:
            return _response(400, {"error": str(exc)}, cfg, origin)

        observations = repo.get_airport_history(code, limit=48)
        return _response(200, {"airportCode": code, "observations": observations}, cfg, origin)

    guidance_match = _AIRPORT_GUIDANCE_RE.match(path)
    if method == "POST" and guidance_match:
        try:
            code = validate_airport_code(guidance_match.group(1))
        except ValueError as exc:
            return _response(400, {"error": str(exc)}, cfg, origin)

        try:
            metar = fetch_metar(code, cfg)
        except WeatherFetchError as exc:
            return _response(
                503,
                {
                    "airportCode": code,
                    "dataStatus": "unavailable",
                    "error": str(exc),
                },
                cfg,
                origin,
            )

        risk = assess_risk(metar, stale_threshold_minutes=cfg.stale_threshold_minutes)
        guidance = generate_guidance(metar, risk, config=cfg, bedrock_client=bedrock_client)
        return _response(
            200,
            {
                **guidance,
                "riskScore": risk.risk_score,
                "riskLevel": risk.risk_level,
                "dataStatus": risk.data_status,
            },
            cfg,
            origin,
        )

    if method == "POST" and path == "/trips":
        try:
            raw_body = event.get("body") or "{}"
            payload = json.loads(raw_body) if isinstance(raw_body, str) else raw_body
            validated = validate_trip_payload(payload)
        except (json.JSONDecodeError, ValueError) as exc:
            return _response(400, {"error": str(exc)}, cfg, origin)

        try:
            public_trip, manage_token = repo.create_trip(validated)
        except Exception:
            return _response(500, {"error": "Unable to save trip."}, cfg, origin)

        try:
            sub = subscribe_trip_email(
                validated["departureAirport"],
                validated["email"],
                config=cfg,
                sns_client=sns_client,
            )
            sub_status = sub["snsSubscriptionStatus"] or "PENDING_CONFIRMATION"
            repo.update_trip_sns_subscription(
                public_trip["tripId"],
                sub["snsSubscriptionArn"],
                sub_status,
            )
            notification_message = (
                "Check your email to confirm SNS alerts for your departure airport."
                if sub_status == "PENDING_CONFIRMATION"
                else "Email alert confirmation could not be verified yet."
                if sub_status == "UNKNOWN"
                else "Email alerts confirmed."
            )
        except Exception:
            sub_status = "FAILED"
            notification_message = (
                "Trip created, but email notification setup failed. Please try again later."
            )

        return _response(
            201,
            {
                "trip": public_trip,
                "manageToken": manage_token,
                "notificationStatus": sub_status,
                "notificationMessage": notification_message,
            },
            cfg,
            origin,
        )

    trip_match = _TRIP_ID_RE.match(path)
    if trip_match:
        trip_id = trip_match.group(1).strip()
        if method == "GET":
            trip = repo.get_trip(trip_id)
            if not trip:
                return _response(404, {"error": "Trip not found."}, cfg, origin)
            return _response(200, trip, cfg, origin)

        if method == "DELETE":
            token = _get_header(headers, "x-manage-token")
            if not token:
                return _response(401, {"error": "Missing X-Manage-Token header."}, cfg, origin)
            try:
                deleted = repo.delete_trip(trip_id, token)
            except PermissionError as exc:
                return _response(403, {"error": str(exc)}, cfg, origin)
            if deleted is None:
                return _response(404, {"error": "Trip not found."}, cfg, origin)
            return _response(200, {"deleted": True}, cfg, origin)

    return _response(404, {"error": "Route not found."}, cfg, origin)
