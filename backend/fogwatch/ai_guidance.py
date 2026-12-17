"""Amazon Bedrock (Nova Micro) guidance with deterministic fallback."""

import json
import re
from typing import Any, Optional

try:
    import boto3
    from botocore.config import Config as BotoConfig
except ImportError:
    boto3 = None  # type: ignore[assignment]
    BotoConfig = None  # type: ignore[assignment,misc]

from fogwatch.config import Config, load_config
from fogwatch.risk_engine import RiskAssessment
from fogwatch.weather import NormalizedMetar

DEFAULT_DISCLAIMER = (
    "FogWatch scores are METAR-based product heuristics, not aviation operating minima or "
    "RVR measurements. Always verify official flight status with your airline."
)

_SYSTEM_PROMPT = (
    "You are an aviation weather explainer for FogWatch. Explain ONLY the provided "
    "deterministic METAR observations and risk score. Never invent measurements, predict "
    "flight delays or cancellations, override the risk score, or treat METAR visibility as "
    "runway visual range (RVR). Mention if dataStatus is stale or incomplete. "
    "Respond ONLY with valid JSON containing keys: summary (string), reasons (array of "
    "strings), recommendations (array of strings), disclaimer (string)."
)


def build_deterministic_guidance(
    metar: Optional[NormalizedMetar],
    risk: RiskAssessment,
) -> dict[str, Any]:
    """Build deterministic explanation and passenger recommendations."""
    reasons: list[str] = []
    recommendations: list[str] = []

    if risk.data_status == "unavailable" or metar is None:
        return {
            "airportCode": risk.airport_code,
            "summary": "Live METAR weather data is currently unavailable.",
            "reasons": ["Latest airport METAR observation could not be retrieved."],
            "recommendations": [
                "Check airline status directly and retry shortly for updated weather."
            ],
            "disclaimer": DEFAULT_DISCLAIMER,
            "source": "deterministic",
        }

    if risk.visibility_score > 0 and metar.visibility_km is not None:
        reasons.append(
            f"Reduced METAR visibility ({metar.visibility_km} km) contributed {risk.visibility_score} risk points."
        )
    if risk.weather_score > 0 and metar.weather:
        reasons.append(
            f"Reported weather phenomena ({metar.weather}) contributed {risk.weather_score} risk points."
        )
    if risk.ceiling_score > 0 and metar.cloud_ceiling_ft is not None:
        reasons.append(
            f"Low cloud ceiling ({metar.cloud_ceiling_ft} ft) contributed {risk.ceiling_score} risk points."
        )
    if risk.gust_score > 0 and metar.wind_gust_kt is not None:
        reasons.append(
            f"Wind gusts ({metar.wind_gust_kt} kt) contributed {risk.gust_score} risk points."
        )

    if not reasons:
        reasons.append("No significant visibility, ceiling, weather, or gust hazards reported.")

    if risk.data_status == "stale":
        reasons.append("Observation is stale and may not reflect current airport conditions.")
    elif risk.data_status == "incomplete":
        reasons.append("One or more METAR measurements are missing (marked unknown).")

    if risk.risk_level in {"High", "Severe"}:
        recommendations.extend([
            "Monitor airline notifications closely and allow extra travel buffer time.",
            "Expect possible weather-related operational delays at departure.",
        ])
    elif risk.risk_level == "Moderate":
        recommendations.append(
            "Check airline updates before leaving for the airport as conditions may fluctuate."
        )
    else:
        recommendations.append("Weather disruption risk is low; follow standard check-in timing.")

    summary = (
        f"{metar.airport_code} shows {risk.risk_level} disruption risk "
        f"({risk.risk_score}/100, {risk.data_status} observation)."
    )

    return {
        "airportCode": metar.airport_code,
        "summary": summary,
        "reasons": reasons,
        "recommendations": recommendations,
        "disclaimer": DEFAULT_DISCLAIMER,
        "source": "deterministic",
    }


_FORBIDDEN_OUTPUT_RE = re.compile(
    r"\b(will\s+be\s+(delayed|cancel+ed|diverted)|flight\s+(is|will)\s+(delayed|cancel+ed|on\s+time)|"
    r"guaranteed\s+to\s+(depart|land|operate)|rvr|runway\s+visual\s+range)\b",
    re.IGNORECASE,
)


def _validate_guidance_json(
    raw_text: str, airport_code: str, risk: RiskAssessment
) -> dict[str, Any]:
    text = raw_text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if len(lines) >= 3:
            text = "\n".join(lines[1:-1]).strip()

    parsed = json.loads(text)
    if not isinstance(parsed, dict):
        raise ValueError("Guidance JSON must be an object.")

    if "riskScore" in parsed and parsed["riskScore"] != risk.risk_score:
        raise ValueError("Model attempted to override riskScore.")
    if "riskLevel" in parsed and str(parsed["riskLevel"]).lower() != str(risk.risk_level).lower():
        raise ValueError("Model attempted to override riskLevel.")

    summary = parsed.get("summary")
    reasons = parsed.get("reasons")
    recommendations = parsed.get("recommendations")
    disclaimer = parsed.get("disclaimer")

    if not isinstance(summary, str) or not summary.strip():
        raise ValueError("Invalid summary.")
    if not isinstance(reasons, list) or not reasons or not all(
        isinstance(r, str) and r.strip() for r in reasons
    ):
        raise ValueError("Invalid reasons.")
    if not isinstance(recommendations, list) or not recommendations or not all(
        isinstance(r, str) and r.strip() for r in recommendations
    ):
        raise ValueError("Invalid recommendations.")
    if not isinstance(disclaimer, str) or not disclaimer.strip():
        raise ValueError("Invalid disclaimer.")

    combined_text = " ".join([summary, *reasons, *recommendations])
    if _FORBIDDEN_OUTPUT_RE.search(combined_text):
        raise ValueError("Model output contains prohibited flight-status or RVR claim.")

    return {
        "airportCode": airport_code,
        "summary": summary.strip(),
        "reasons": [r.strip() for r in reasons],
        "recommendations": [r.strip() for r in recommendations],
        "disclaimer": DEFAULT_DISCLAIMER,
        "source": "bedrock",
    }


def _get_bedrock_client(config: Config) -> Any:
    if boto3 is None:
        raise RuntimeError("boto3 is not installed.")
    boto_cfg = (
        BotoConfig(connect_timeout=5, read_timeout=10, retries={"max_attempts": 1})
        if BotoConfig is not None
        else None
    )
    return boto3.client("bedrock-runtime", region_name=config.aws_region, config=boto_cfg)


def generate_guidance(
    metar: Optional[NormalizedMetar],
    risk: RiskAssessment,
    config: Optional[Config] = None,
    bedrock_client: Optional[Any] = None,
) -> dict[str, Any]:
    """Generate structured guidance via Bedrock Converse API with deterministic fallback."""
    cfg = config or load_config()

    if metar is None or risk.data_status == "unavailable":
        return build_deterministic_guidance(metar, risk)

    if bedrock_client is None and not cfg.bedrock_model_id:
        return build_deterministic_guidance(metar, risk)

    weather_context = {
        "airportCode": metar.airport_code,
        "observedAt": metar.observed_at,
        "visibilityKm": metar.visibility_km,
        "weather": metar.weather,
        "cloudCeilingFt": metar.cloud_ceiling_ft,
        "windSpeedKt": metar.wind_speed_kt,
        "windGustKt": metar.wind_gust_kt,
        "riskScore": risk.risk_score,
        "riskLevel": risk.risk_level,
        "dataStatus": risk.data_status,
        "confidence": risk.confidence,
    }

    try:
        client = bedrock_client or _get_bedrock_client(cfg)
        model_id = cfg.bedrock_model_id or "apac.amazon.nova-micro-v1:0"
        response = client.converse(
            modelId=model_id,
            system=[{"text": _SYSTEM_PROMPT}],
            messages=[
                {
                    "role": "user",
                    "content": [{"text": json.dumps(weather_context)}],
                }
            ],
            inferenceConfig={"maxTokens": 300, "temperature": 0.2},
        )
        content_blocks = response["output"]["message"]["content"]
        raw_text = content_blocks[0]["text"]
        return _validate_guidance_json(raw_text, metar.airport_code, risk)
    except Exception:
        return build_deterministic_guidance(metar, risk)
