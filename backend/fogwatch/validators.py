"""Input validators for FogWatch."""

import re
from typing import Any

from fogwatch.config import SUPPORTED_AIRPORTS

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def validate_airport_code(code: str) -> str:
    """Normalize and validate an ICAO airport code against supported airports."""
    if not isinstance(code, str):
        raise ValueError("Airport code must be a string.")
    normalized = code.strip().upper()
    if normalized not in SUPPORTED_AIRPORTS:
        raise ValueError(f"Unsupported airport code: {code}")
    return normalized


def validate_email(email: Any) -> str:
    """Validate and normalize an email address."""
    if not isinstance(email, str):
        raise ValueError("Email must be a string.")
    normalized = email.strip().lower()
    if len(normalized) > 254 or not _EMAIL_RE.match(normalized):
        raise ValueError("Invalid email address.")
    return normalized


def validate_trip_payload(payload: Any) -> dict[str, str]:
    """Validate trip creation payload including departureAirport and arrivalAirport."""
    if not isinstance(payload, dict):
        raise ValueError("Request body must be a JSON object.")

    departure = validate_airport_code(payload.get("departureAirport", ""))
    arrival = validate_airport_code(payload.get("arrivalAirport", ""))
    email = validate_email(payload.get("email"))

    result: dict[str, str] = {
        "departureAirport": departure,
        "arrivalAirport": arrival,
        "email": email,
    }

    flight_number = payload.get("flightNumber")
    if flight_number is not None and str(flight_number).strip():
        fn = str(flight_number).strip().upper()
        if len(fn) > 16:
            raise ValueError("Invalid flightNumber.")
        result["flightNumber"] = fn

    flight_date = payload.get("flightDate")
    if flight_date is not None and str(flight_date).strip():
        fd = str(flight_date).strip()
        if not _DATE_RE.match(fd):
            raise ValueError("flightDate must be YYYY-MM-DD.")
        result["flightDate"] = fd

    return result
