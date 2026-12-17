import io
import json
from pathlib import Path
import unittest
import urllib.error
from unittest.mock import patch

from fogwatch.config import load_config
from fogwatch.validators import validate_airport_code
from fogwatch.weather import WeatherFetchError, fetch_metar, normalize_metar

FIXTURES = json.loads(
    (Path(__file__).parent / "fixtures" / "metar_samples.json").read_text(encoding="utf-8")
)


class _FakeResponse:
    def __init__(self, body: str, status: int = 200) -> None:
        self._stream = io.BytesIO(body.encode("utf-8"))
        self.status = status

    def read(self) -> bytes:
        return self._stream.read()

    def __enter__(self) -> "_FakeResponse":
        return self

    def __exit__(self, *args: object) -> None:
        return None


class TestWeatherAndValidators(unittest.TestCase):
    def test_invalid_airport(self) -> None:
        self.assertEqual(validate_airport_code(" vidp "), "VIDP")
        with self.assertRaises(ValueError):
            validate_airport_code("KJFK")

    def test_normalize_clear_metar(self) -> None:
        obs = normalize_metar("VIDP", FIXTURES["clear_vidp"])
        self.assertEqual(obs.airport_code, "VIDP")
        self.assertEqual(obs.observed_at, "2025-12-17T12:00:00Z")
        self.assertGreaterEqual(obs.visibility_km or 0, 16.0)
        self.assertTrue(obs.sky_clear)
        self.assertIsNone(obs.cloud_ceiling_ft)
        self.assertIsNone(obs.wind_gust_kt)
        self.assertIn("CAVOK", obs.raw_metar or "")

    def test_empty_metar_http_204_and_malformed_json(self) -> None:
        cfg = load_config()
        with patch("urllib.request.urlopen", return_value=_FakeResponse("", status=204)):
            with self.assertRaises(WeatherFetchError):
                fetch_metar("VIDP", cfg)

        with patch("urllib.request.urlopen", return_value=_FakeResponse("[]", status=200)):
            with self.assertRaises(WeatherFetchError):
                fetch_metar("VIDP", cfg)

        with patch("urllib.request.urlopen", return_value=_FakeResponse("{bad", status=200)):
            with self.assertRaises(WeatherFetchError):
                fetch_metar("VIDP", cfg)

    def test_bounded_retry_on_network_failure(self) -> None:
        cfg = load_config()
        payload = json.dumps([FIXTURES["clear_vidp"]])
        with patch(
            "urllib.request.urlopen",
            side_effect=[urllib.error.URLError("timeout"), _FakeResponse(payload)],
        ) as mocked:
            obs = fetch_metar("VIDP", cfg)
            self.assertEqual(obs.airport_code, "VIDP")
            self.assertEqual(mocked.call_count, 2)


if __name__ == "__main__":
    unittest.main()
