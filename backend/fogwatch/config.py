"""Environment-driven configuration for FogWatch backend."""

from dataclasses import dataclass
import os

SUPPORTED_AIRPORTS: tuple[str, ...] = (
    "VIDP",
    "VAAH",
    "VABB",
    "VOBL",
    "VOMM",
    "VOHS",
    "VECC",
)


@dataclass(frozen=True)
class Config:
    aws_region: str
    trips_table_name: str
    observations_table_name: str
    bedrock_model_id: str
    metar_api_url: str
    metar_timeout_seconds: int
    metar_max_retries: int
    metar_user_agent: str
    stale_threshold_minutes: int
    sns_topic_prefix: str
    allowed_origins: tuple[str, ...]
    test_mode_enabled: bool


def _parse_int(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    return int(raw) if raw.isdigit() else default


def load_config() -> Config:
    """Load backend configuration from environment variables."""
    raw_origins = os.getenv("ALLOWED_ORIGINS", "")
    origins = tuple(o.strip() for o in raw_origins.split(",") if o.strip())

    return Config(
        aws_region=os.getenv("AWS_REGION", "ap-south-1").strip(),
        trips_table_name=os.getenv("TRIPS_TABLE_NAME", "FogWatchTrips").strip(),
        observations_table_name=os.getenv(
            "OBSERVATIONS_TABLE_NAME", "FogWatchObservations"
        ).strip(),
        bedrock_model_id=os.getenv("BEDROCK_MODEL_ID", "").strip(),
        metar_api_url=os.getenv(
            "METAR_API_URL", "https://aviationweather.gov/api/data/metar"
        ).strip(),
        metar_timeout_seconds=_parse_int("METAR_TIMEOUT_SECONDS", 10),
        metar_max_retries=_parse_int("METAR_MAX_RETRIES", 2),
        metar_user_agent=os.getenv(
            "METAR_USER_AGENT", "FogWatch/1.0 (Airport Disruption Intelligence)"
        ).strip(),
        stale_threshold_minutes=_parse_int("STALE_THRESHOLD_MINUTES", 90),
        sns_topic_prefix=os.getenv("SNS_TOPIC_PREFIX", "FogWatch-").strip(),
        allowed_origins=origins,
        test_mode_enabled=False,
    )
