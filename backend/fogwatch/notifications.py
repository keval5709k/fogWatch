"""SNS topic management, trip email subscription, and alert formatting."""

from typing import Any, Optional

try:
    import boto3
except ImportError:
    boto3 = None  # type: ignore[assignment]

from fogwatch.config import Config, load_config
from fogwatch.validators import validate_airport_code

AIRPORT_NAMES: dict[str, str] = {
    "VIDP": "Indira Gandhi International Airport",
    "VAAH": "Sardar Vallabhbhai Patel International Airport",
    "VABB": "Chhatrapati Shivaji Maharaj International Airport",
    "VOBL": "Kempegowda International Airport",
    "VOMM": "Chennai International Airport",
    "VOHS": "Rajiv Gandhi International Airport",
    "VECC": "Netaji Subhas Chandra Bose International Airport",
}

ALERT_DISCLAIMER = (
    "Note: This is an airport-level weather alert for your departure airport and does not "
    "contain verified flight-specific status. Always confirm flight status with your airline."
)


def _get_sns_client(config: Config) -> Any:
    if boto3 is None:
        raise RuntimeError("boto3 is required when sns_client is not provided.")
    return boto3.client("sns", region_name=config.aws_region)


def topic_name_for_airport(airport_code: str, config: Optional[Config] = None) -> str:
    cfg = config or load_config()
    code = validate_airport_code(airport_code)
    return f"{cfg.sns_topic_prefix}{code}"


def ensure_airport_topic(
    airport_code: str,
    config: Optional[Config] = None,
    sns_client: Optional[Any] = None,
) -> str:
    """Create or reuse the Standard SNS topic FogWatch-{ICAO} and return its ARN."""
    cfg = config or load_config()
    client = sns_client or _get_sns_client(cfg)
    name = topic_name_for_airport(airport_code, cfg)
    resp = client.create_topic(Name=name)
    topic_arn = resp.get("TopicArn")
    if not isinstance(topic_arn, str) or not topic_arn:
        raise RuntimeError(f"SNS create_topic did not return a valid TopicArn for {name}.")
    return topic_arn


def subscribe_trip_email(
    airport_code: str,
    email: str,
    config: Optional[Config] = None,
    sns_client: Optional[Any] = None,
) -> dict[str, Optional[str]]:
    """Subscribe a passenger email to the departure airport SNS topic."""
    cfg = config or load_config()
    client = sns_client or _get_sns_client(cfg)
    topic_arn = ensure_airport_topic(airport_code, config=cfg, sns_client=client)

    resp = client.subscribe(
        TopicArn=topic_arn,
        Protocol="email",
        Endpoint=email,
        ReturnSubscriptionArn=True,
    )
    raw_arn = resp.get("SubscriptionArn")
    if not isinstance(raw_arn, str) or "pending" in raw_arn.lower():
        return {
            "snsSubscriptionArn": None,
            "snsSubscriptionStatus": "PENDING_CONFIRMATION",
        }

    # An ARN returned by Subscribe is not confirmation evidence. This can occur
    # for an existing subscription, so verify its SNS attributes before storing it.
    try:
        attributes = client.get_subscription_attributes(SubscriptionArn=raw_arn).get("Attributes", {})
        is_confirmed = (
            isinstance(attributes, dict)
            and attributes.get("SubscriptionArn") == raw_arn
            and str(attributes.get("PendingConfirmation", "true")).lower() == "false"
        )
    except Exception:
        is_confirmed = False
    return {
        "snsSubscriptionArn": raw_arn if is_confirmed else None,
        "snsSubscriptionStatus": "CONFIRMED" if is_confirmed else "UNKNOWN",
    }


def format_airport_alert_message(
    airport_code: str,
    observed_at: str,
    current_risk_score: int,
    current_risk_level: str,
    previous_risk_score: Optional[int] = None,
    current_visibility_km: Optional[float] = None,
    previous_visibility_km: Optional[float] = None,
) -> tuple[str, str]:
    """Build structured airport weather alert subject and body comparing observations."""
    code = validate_airport_code(airport_code)
    airport_name = AIRPORT_NAMES.get(code, code)

    subject = f"FogWatch Alert: {code} {current_risk_level} Disruption Risk ({current_risk_score}/100)"
    lines: list[str] = [
        f"Airport: {airport_name} ({code})",
        f"Observation Time (UTC): {observed_at}",
        f"Current Risk: {current_risk_score}/100 ({current_risk_level})",
    ]

    comparisons: list[str] = []
    if previous_risk_score is not None:
        if current_risk_score > previous_risk_score:
            comparisons.append(
                f"Risk increased from {previous_risk_score} to {current_risk_score}."
            )
        elif current_risk_score < previous_risk_score:
            comparisons.append(
                f"Risk decreased from {previous_risk_score} to {current_risk_score}."
            )
        else:
            comparisons.append(f"Risk remained steady at {current_risk_score}.")

    if previous_visibility_km is not None and current_visibility_km is not None:
        if current_visibility_km < previous_visibility_km:
            comparisons.append(
                f"Visibility fell from {previous_visibility_km} km to {current_visibility_km} km."
            )
        elif current_visibility_km > previous_visibility_km:
            comparisons.append(
                f"Visibility improved from {previous_visibility_km} km to {current_visibility_km} km."
            )
        else:
            comparisons.append(f"Visibility held at {current_visibility_km} km.")

    if comparisons:
        lines.append("Changes: " + " ".join(comparisons))

    lines.extend(["", ALERT_DISCLAIMER])
    return subject, "\n".join(lines)


def publish_airport_alert(
    airport_code: str,
    subject: str,
    message: str,
    config: Optional[Config] = None,
    sns_client: Optional[Any] = None,
) -> str:
    """Publish an airport-level weather alert to FogWatch-{ICAO}."""
    cfg = config or load_config()
    client = sns_client or _get_sns_client(cfg)
    topic_arn = ensure_airport_topic(airport_code, config=cfg, sns_client=client)
    resp = client.publish(TopicArn=topic_arn, Subject=subject[:100], Message=message)
    return str(resp.get("MessageId", ""))
