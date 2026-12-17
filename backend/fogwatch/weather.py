"""AviationWeather.gov METAR client and normalizer."""

from dataclasses import dataclass
from datetime import datetime, timezone
import json
from typing import Any, Optional
import urllib.error
import urllib.parse
import urllib.request

from fogwatch.config import Config, load_config
from fogwatch.validators import validate_airport_code

STATUTE_MILE_TO_KM = 1.609


class WeatherFetchError(Exception):
    """Raised when METAR retrieval or parsing fails."""


@dataclass(frozen=True)
class NormalizedMetar:
    airport_code: str
    observed_at: Optional[str]
    visibility_km: Optional[float]
    weather: Optional[str]
    cloud_ceiling_ft: Optional[int]
    sky_clear: bool
    wind_speed_kt: Optional[float]
    wind_gust_kt: Optional[float]
    raw_metar: Optional[str]


def _parse_obs_time(obs_time: Any) -> Optional[str]:
    if obs_time is None or isinstance(obs_time, bool):
        return None
    try:
        ts = int(obs_time)
    except (TypeError, ValueError):
        return None
    if ts <= 0:
        return None
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_visibility_km(visib: Any) -> Optional[float]:
    if visib is None or isinstance(visib, bool):
        return None
    if isinstance(visib, (int, float)):
        return round(float(visib) * STATUTE_MILE_TO_KM, 2) if visib >= 0 else None
    if isinstance(visib, str):
        text = visib.strip()
        if not text:
            return None
        if text.endswith("+"):
            text = text[:-1].strip()
        try:
            miles = float(text)
        except ValueError:
            return None
        return round(miles * STATUTE_MILE_TO_KM, 2) if miles >= 0 else None
    return None


def _parse_float(value: Any) -> Optional[float]:
    if value is None or isinstance(value, bool):
        return None
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    return parsed if parsed >= 0 else None


def _parse_clouds(clouds: Any, raw_metar: Optional[str]) -> tuple[Optional[int], bool]:
    if isinstance(clouds, list):
        if len(clouds) == 0:
            raw_upper = (raw_metar or "").upper()
            if " CLR" in raw_upper or " NSC" in raw_upper or " CAVOK" in raw_upper:
                return None, True
            return None, False

        ceilings: list[int] = []
        has_cloud_info = False
        for layer in clouds:
            if not isinstance(layer, dict):
                continue
            cover = str(layer.get("cover", "")).strip().upper()
            if cover:
                has_cloud_info = True
            if cover in {"BKN", "OVC"}:
                base = layer.get("base")
                if isinstance(base, (int, float)) and not isinstance(base, bool) and base >= 0:
                    ceilings.append(int(base))
        if ceilings:
            return min(ceilings), False
        return None, has_cloud_info
    return None, False


def normalize_metar(airport_code: str, record: dict[str, Any]) -> NormalizedMetar:
    """Normalize a single AviationWeather.gov METAR JSON record."""
    code = validate_airport_code(airport_code)
    if not isinstance(record, dict):
        raise WeatherFetchError("METAR record must be a JSON object.")

    raw_ob = record.get("rawOb")
    raw_metar = str(raw_ob).strip() if isinstance(raw_ob, str) and raw_ob.strip() else None

    wx_raw = record.get("wxString")
    weather = str(wx_raw).strip().upper() if isinstance(wx_raw, str) and wx_raw.strip() else None

    ceiling_ft, sky_clear = _parse_clouds(record.get("clouds"), raw_metar)

    return NormalizedMetar(
        airport_code=code,
        observed_at=_parse_obs_time(record.get("obsTime")),
        visibility_km=_parse_visibility_km(record.get("visib")),
        weather=weather,
        cloud_ceiling_ft=ceiling_ft,
        sky_clear=sky_clear,
        wind_speed_kt=_parse_float(record.get("wspd")),
        wind_gust_kt=_parse_float(record.get("wgst")),
        raw_metar=raw_metar,
    )


def fetch_metar(airport_code: str, config: Optional[Config] = None) -> NormalizedMetar:
    """Fetch and normalize the latest METAR for a supported airport."""
    cfg = config or load_config()
    code = validate_airport_code(airport_code)
    query = urllib.parse.urlencode({"ids": code, "format": "json"})
    url = f"{cfg.metar_api_url}?{query}"
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": cfg.metar_user_agent,
            "Accept": "application/json",
        },
        method="GET",
    )

    last_error: Optional[Exception] = None
    attempts = max(1, cfg.metar_max_retries + 1)
    for _ in range(attempts):
        try:
            with urllib.request.urlopen(req, timeout=cfg.metar_timeout_seconds) as resp:
                status = getattr(resp, "status", 200)
                if status == 204:
                    raise WeatherFetchError(f"No METAR content (HTTP 204) for {code}.")
                body = resp.read().decode("utf-8").strip()
                if not body:
                    raise WeatherFetchError(f"Empty METAR response for {code}.")
                payload = json.loads(body)
                if not isinstance(payload, list) or not payload:
                    raise WeatherFetchError(f"Empty METAR list for {code}.")
                return normalize_metar(code, payload[0])
        except WeatherFetchError:
            raise
        except json.JSONDecodeError as exc:
            raise WeatherFetchError(f"Malformed METAR JSON for {code}: {exc}") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_error = exc

    raise WeatherFetchError(f"Failed to fetch METAR for {code}: {last_error}")
