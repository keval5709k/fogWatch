"""Scheduled EventBridge background monitoring Lambda handler."""

from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Optional

from fogwatch.config import Config, load_config
from fogwatch.notifications import format_airport_alert_message, publish_airport_alert
from fogwatch.risk_engine import assess_risk
from fogwatch.storage import FogWatchStorage
from fogwatch.weather import NormalizedMetar, fetch_metar

COOLDOWN_MINUTES = 60
CHECK_INTERVAL_MINUTES = 15


def _should_trigger_alert(
    current_score: int,
    current_level: str,
    prev_obs: Optional[dict[str, Any]],
    alert_state: Optional[dict[str, Any]],
    now: datetime,
) -> bool:
    prev_score = prev_obs.get("riskScore") if prev_obs else None
    prev_level = prev_obs.get("riskLevel") if prev_obs else None

    crossed_high_or_severe = current_level in {"High", "Severe"} and prev_level not in {
        "High",
        "Severe",
    }
    jumped_15_plus = isinstance(prev_score, (int, float)) and (current_score - int(prev_score)) >= 15

    if not (crossed_high_or_severe or jumped_15_plus):
        return False

    if alert_state and alert_state.get("lastAlertAt"):
        try:
            last_dt = datetime.fromisoformat(
                str(alert_state["lastAlertAt"]).replace("Z", "+00:00")
            )
            within_cooldown = (now - last_dt) < timedelta(minutes=COOLDOWN_MINUTES)
            if within_cooldown:
                severe_escalation = (
                    current_level == "Severe" and alert_state.get("lastAlertLevel") != "Severe"
                )
                return severe_escalation
        except ValueError:
            pass

    return True


def handler(
    event: dict[str, Any],
    context: Any = None,
    storage: Optional[FogWatchStorage] = None,
    config: Optional[Config] = None,
    sns_client: Optional[Any] = None,
    weather_fetcher: Optional[Callable[[str, Config], NormalizedMetar]] = None,
    now: Optional[datetime] = None,
) -> dict[str, Any]:
    """Run scheduled 15-minute weather monitoring across due active trips."""
    cfg = config or load_config()
    repo = storage or FogWatchStorage(config=cfg)
    fetcher = weather_fetcher or fetch_metar
    ref_now = now or datetime.now(timezone.utc)
    now_iso = ref_now.strftime("%Y-%m-%dT%H:%M:%SZ")
    next_check_iso = (ref_now + timedelta(minutes=CHECK_INTERVAL_MINUTES)).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )

    due_trips = repo.query_due_active_trips(now_iso)
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for trip in due_trips:
        dep = trip.get("departureAirport")
        if dep:
            grouped[dep].append(trip)

    summary: dict[str, Any] = {
        "checkedAirports": 0,
        "alertsPublished": 0,
        "updatedTrips": 0,
        "failedAirports": [],
    }

    for airport_code, trips in grouped.items():
        try:
            metar = fetcher(airport_code, cfg)
            risk = assess_risk(
                metar,
                now=ref_now,
                stale_threshold_minutes=cfg.stale_threshold_minutes,
            )

            # Never alert on stale, incomplete, or unavailable data
            if (
                risk.data_status == "fresh"
                and metar.observed_at is not None
                and risk.risk_score is not None
                and risk.risk_level is not None
            ):
                history = repo.get_airport_history(airport_code, limit=10)
                prev_obs = next(
                    (h for h in history if h.get("observedAt", "") < metar.observed_at),
                    None,
                )
                repo.save_distinct_observation(metar, risk, now=ref_now)

                alert_state = repo.get_latest_alert_state(airport_code)
                if _should_trigger_alert(
                    risk.risk_score,
                    risk.risk_level,
                    prev_obs,
                    alert_state,
                    ref_now,
                ):
                    if repo.claim_alert_delivery(airport_code, metar.observed_at, ref_now):
                        subject, body = format_airport_alert_message(
                            airport_code=airport_code,
                            observed_at=metar.observed_at,
                            current_risk_score=risk.risk_score,
                            current_risk_level=risk.risk_level,
                            previous_risk_score=(
                                int(prev_obs["riskScore"])
                                if prev_obs and prev_obs.get("riskScore") is not None
                                else None
                            ),
                            current_visibility_km=metar.visibility_km,
                            previous_visibility_km=(
                                float(prev_obs["visibility"])
                                if prev_obs and prev_obs.get("visibility") is not None
                                else None
                            ),
                        )
                        try:
                            publish_airport_alert(
                                airport_code,
                                subject,
                                body,
                                config=cfg,
                                sns_client=sns_client,
                            )
                        except Exception:
                            repo.mark_alert_failed(airport_code, metar.observed_at)
                            raise

                        try:
                            repo.mark_alert_sent(
                                airport_code,
                                metar.observed_at,
                                risk.risk_level,
                                ref_now,
                            )
                        except Exception:
                            pass
                        summary["alertsPublished"] += 1

            for trip in trips:
                if repo.update_trip_next_check(trip["tripId"], next_check_iso):
                    summary["updatedTrips"] += 1

            summary["checkedAirports"] += 1
        except Exception:
            summary["failedAirports"].append(airport_code)

    return summary
