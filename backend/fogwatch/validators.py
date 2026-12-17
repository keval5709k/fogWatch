"""Input validators for FogWatch."""

from fogwatch.config import SUPPORTED_AIRPORTS


def validate_airport_code(code: str) -> str:
    """Normalize and validate an ICAO airport code against supported airports."""
    if not isinstance(code, str):
        raise ValueError("Airport code must be a string.")
    normalized = code.strip().upper()
    if normalized not in SUPPORTED_AIRPORTS:
        raise ValueError(f"Unsupported airport code: {code}")
    return normalized
