from datetime import datetime, timedelta, timezone
import unittest

from fogwatch.risk_engine import assess_risk, calculate_trend
from fogwatch.weather import NormalizedMetar

NOW = datetime(2025, 12, 17, 12, 30, tzinfo=timezone.utc)
FRESH_OBS = "2025-12-17T12:00:00Z"


def _obs(**overrides: object) -> NormalizedMetar:
    base = {
        "airport_code": "VIDP",
        "observed_at": FRESH_OBS,
        "visibility_km": 16.09,
        "weather": None,
        "cloud_ceiling_ft": None,
        "sky_clear": True,
        "wind_speed_kt": 6.0,
        "wind_gust_kt": None,
        "raw_metar": "VIDP 171200Z 27006KT CAVOK",
    }
    base.update(overrides)
    return NormalizedMetar(**base)  # type: ignore[arg-type]


class TestRiskEngine(unittest.TestCase):
    def test_clear_weather(self) -> None:
        res = assess_risk(_obs(), now=NOW)
        self.assertEqual(res.risk_score, 0)
        self.assertEqual(res.risk_level, "Low")
        self.assertEqual(res.data_status, "fresh")
        self.assertEqual(res.confidence, "high")

    def test_visibility_thresholds(self) -> None:
        cases = [(0.3, 45), (0.8, 38), (1.5, 28), (3.0, 18), (4.5, 10), (6.0, 0)]
        for vis, expected in cases:
            res = assess_risk(_obs(visibility_km=vis), now=NOW)
            self.assertEqual(res.visibility_score, expected)

    def test_fg_and_mist_no_double_count(self) -> None:
        fg = assess_risk(_obs(weather="FG BR"), now=NOW)
        br = assess_risk(_obs(weather="BR"), now=NOW)
        hz = assess_risk(_obs(weather="HZ"), now=NOW)
        self.assertEqual(fg.weather_score, 25)
        self.assertEqual(br.weather_score, 12)
        self.assertEqual(hz.weather_score, 5)

    def test_low_ceiling(self) -> None:
        res = assess_risk(_obs(cloud_ceiling_ft=150, sky_clear=False), now=NOW)
        self.assertEqual(res.ceiling_score, 20)

    def test_strong_gust(self) -> None:
        res = assess_risk(_obs(wind_gust_kt=36.0), now=NOW)
        self.assertEqual(res.gust_score, 10)

    def test_combined_score_and_cap(self) -> None:
        res = assess_risk(
            _obs(
                visibility_km=0.2,
                weather="FG",
                cloud_ceiling_ft=100,
                sky_clear=False,
                wind_gust_kt=40.0,
            ),
            now=NOW,
        )
        self.assertEqual(res.risk_score, 100)
        self.assertEqual(res.risk_level, "Severe")

    def test_missing_visibility(self) -> None:
        res = assess_risk(_obs(visibility_km=None), now=NOW)
        self.assertEqual(res.visibility_score, 0)
        self.assertEqual(res.data_status, "incomplete")
        self.assertEqual(res.confidence, "low")

    def test_missing_cloud_and_wind(self) -> None:
        res = assess_risk(
            _obs(cloud_ceiling_ft=None, sky_clear=False, wind_speed_kt=None),
            now=NOW,
        )
        self.assertEqual(res.data_status, "incomplete")
        self.assertEqual(res.confidence, "medium")

    def test_stale_observation(self) -> None:
        old_time = (NOW - timedelta(minutes=120)).strftime("%Y-%m-%dT%H:%M:%SZ")
        res = assess_risk(_obs(observed_at=old_time), now=NOW)
        self.assertEqual(res.data_status, "stale")
        self.assertEqual(res.confidence, "medium")

    def test_duplicate_timestamp_trend(self) -> None:
        same_ts = [
            ("2025-12-17T11:00:00Z", 20),
            ("2025-12-17T11:00:00Z", 60),
        ]
        self.assertEqual(calculate_trend(same_ts), "unknown")

        distinct_ts = [
            ("2025-12-17T11:00:00Z", 20),
            ("2025-12-17T11:30:00Z", 45),
        ]
        self.assertEqual(calculate_trend(distinct_ts), "deteriorating")


if __name__ == "__main__":
    unittest.main()
