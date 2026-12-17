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
    metar_user_agent: str
    sns_topic_prefix: str
    allowed_origins: tuple[str, ...]
    test_mode_enabled: bool


def load_config() -> Config:
    """Load backend configuration from environment variables."""
    raw_origins = os.getenv("ALLOWED_ORIGINS", "")
    origins = tuple(o.strip() for o in raw_origins.split(",") if o.strip())

    timeout_raw = os.getenv("METAR_TIMEOUT_SECONDS", "10").strip()
    timeout_seconds = int(timeout_raw) if timeout_raw.isdigit() else 10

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
        metar_timeout_seconds=timeout_seconds,
        metar_user_agent=os.getenv(
            "METAR_USER_AGENT", "FogWatch/1.0 (Airport Disruption Intelligence)"
        ).strip(),
        sns_topic_prefix=os.getenv("SNS_TOPIC_PREFIX", "FogWatch-").strip(),
        allowed_origins=origins,
        test_mode_enabled=False,
    )
