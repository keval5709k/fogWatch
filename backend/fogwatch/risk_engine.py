"""Deterministic weather disruption risk engine shared by API and monitor."""

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Iterable, Optional

from fogwatch.weather import NormalizedMetar

MAX_VISIBILITY_SCORE = 45
MAX_WEATHER_SCORE = 25
MAX_CEILING_SCORE = 20
MAX_GUST_SCORE = 10
MAX_TOTAL_SCORE = 100

_PHENOMENA_SCORES: tuple[tuple[str, int], ...] = (
    ("FZFG", 25),
    ("FG", 25),
    ("+TS", 24),
    ("TS", 22),
    ("SQ", 22),
    ("FC", 22),
    ("+RA", 18),
    ("+SN", 18),
    ("BLSN", 15),
    ("BR", 12),
    ("DZ", 10),
    ("RA", 10),
    ("SN", 12),
    ("HZ", 5),
    ("FU", 5),
    ("DU", 5),
    ("SA", 5),
)


@dataclass(frozen=True)
class RiskAssessment:
    airport_code: str
    observed_at: Optional[str]
    risk_score: Optional[int]
    risk_level: Optional[str]
    data_status: str
    confidence: str
    age_minutes: Optional[int]
    visibility_score: int
    weather_score: int
    ceiling_score: int
    gust_score: int


def _score_visibility(visibility_km: Optional[float]) -> int:
    if visibility_km is None:
        return 0
    if visibility_km < 0.5:
        return 45
    if visibility_km < 1.0:
        return 38
    if visibility_km < 2.0:
        return 28
    if visibility_km < 3.5:
        return 18
    if visibility_km < 5.0:
        return 10
    return 0


def _score_weather(wx_string: Optional[str]) -> int:
    if not wx_string:
        return 0
    tokens = wx_string.upper().split()
    best = 0
    for token in tokens:
        for code, points in _PHENOMENA_SCORES:
            if code in token:
                best = max(best, points)
                break
    return min(MAX_WEATHER_SCORE, best)


def _score_ceiling(ceiling_ft: Optional[int], sky_clear: bool) -> int:
    if sky_clear or ceiling_ft is None:
        return 0
    if ceiling_ft < 200:
        return 20
    if ceiling_ft < 500:
        return 15
    if ceiling_ft < 1000:
        return 10
    if ceiling_ft < 1500:
        return 5
    return 0


def _score_gust(gust_kt: Optional[float]) -> int:
    if gust_kt is None:
        return 0
    if gust_kt >= 35:
        return 10
    if gust_kt >= 25:
        return 6
    if gust_kt >= 18:
        return 3
    return 0


def risk_level_for_score(score: int) -> str:
    if score >= 75:
        return "Severe"
    if score >= 50:
        return "High"
    if score >= 25:
        return "Moderate"
    return "Low"


def _compute_age_minutes(observed_at: Optional[str], now: datetime) -> Optional[int]:
    if not observed_at:
        return None
    try:
        obs_dt = datetime.fromisoformat(observed_at.replace("Z", "+00:00"))
    except ValueError:
        return None
    delta = (now - obs_dt).total_seconds()
    return max(0, int(delta // 60))


def assess_risk(
    metar: Optional[NormalizedMetar],
    now: Optional[datetime] = None,
    stale_threshold_minutes: int = 90,
) -> RiskAssessment:
    """Calculate deterministic risk score, freshness, and confidence."""
    if metar is None or metar.observed_at is None:
        return RiskAssessment(
            airport_code=metar.airport_code if metar else "",
            observed_at=None,
            risk_score=None,
            risk_level=None,
            data_status="unavailable",
            confidence="low",
            age_minutes=None,
            visibility_score=0,
            weather_score=0,
            ceiling_score=0,
            gust_score=0,
        )

    ref_now = now or datetime.now(timezone.utc)
    age_minutes = _compute_age_minutes(metar.observed_at, ref_now)

    vis_pts = min(MAX_VISIBILITY_SCORE, _score_visibility(metar.visibility_km))
    wx_pts = min(MAX_WEATHER_SCORE, _score_weather(metar.weather))
    ceil_pts = min(MAX_CEILING_SCORE, _score_ceiling(metar.cloud_ceiling_ft, metar.sky_clear))
    gust_pts = min(MAX_GUST_SCORE, _score_gust(metar.wind_gust_kt))
    total = min(MAX_TOTAL_SCORE, vis_pts + wx_pts + ceil_pts + gust_pts)

    missing_visibility = metar.visibility_km is None
    missing_cloud = metar.cloud_ceiling_ft is None and not metar.sky_clear
    missing_wind = metar.wind_speed_kt is None
    is_incomplete = missing_visibility or missing_cloud or missing_wind
    is_stale = age_minutes is None or age_minutes > stale_threshold_minutes

    if is_stale:
        data_status = "stale"
    elif is_incomplete:
        data_status = "incomplete"
    else:
        data_status = "fresh"

    if missing_visibility:
        confidence = "low"
    elif is_stale or is_incomplete:
        confidence = "medium"
    else:
        confidence = "high"

    return RiskAssessment(
        airport_code=metar.airport_code,
        observed_at=metar.observed_at,
        risk_score=total,
        risk_level=risk_level_for_score(total),
        data_status=data_status,
        confidence=confidence,
        age_minutes=age_minutes,
        visibility_score=vis_pts,
        weather_score=wx_pts,
        ceiling_score=ceil_pts,
        gust_score=gust_pts,
    )


def calculate_trend(observations: Iterable[tuple[str, Optional[int]]]) -> str:
    """Compute trend from (observedAt, riskScore) pairs using distinct timestamps only."""
    by_timestamp: dict[str, int] = {}
    for observed_at, score in observations:
        if observed_at and score is not None and observed_at not in by_timestamp:
            by_timestamp[observed_at] = score

    if len(by_timestamp) < 2:
        return "unknown"

    ordered = sorted(by_timestamp.items(), key=lambda item: item[0])
    previous_score = ordered[-2][1]
    latest_score = ordered[-1][1]
    delta = latest_score - previous_score

    if delta >= 5:
        return "deteriorating"
    if delta <= -5:
        return "improving"
    return "stable"
