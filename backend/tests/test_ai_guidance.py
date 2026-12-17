from datetime import datetime, timedelta, timezone
import json
import unittest
from unittest.mock import MagicMock, patch

from fogwatch.ai_guidance import generate_guidance
from fogwatch.api_handler import handler
from fogwatch.config import load_config
from fogwatch.risk_engine import assess_risk
from fogwatch.weather import NormalizedMetar, WeatherFetchError

NOW = datetime.now(timezone.utc)
FRESH_OBS = (NOW - timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%SZ")


def _sample_metar(observed_at: str = FRESH_OBS, visibility_km: float | None = 0.8) -> NormalizedMetar:
    return NormalizedMetar(
        airport_code="VIDP",
        observed_at=observed_at,
        visibility_km=visibility_km,
        weather="FG",
        cloud_ceiling_ft=300,
        sky_clear=False,
        wind_speed_kt=4.0,
        wind_gust_kt=None,
        raw_metar="VIDP 171200Z 00004KT 0800 FG OVC003",
    )


class TestAiGuidance(unittest.TestCase):
    def test_valid_bedrock_converse_response(self) -> None:
        metar = _sample_metar()
        risk = assess_risk(metar, now=NOW)
        mock_bedrock = MagicMock()
        mock_bedrock.converse.return_value = {
            "output": {
                "message": {
                    "content": [
                        {
                            "text": json.dumps(
                                {
                                    "summary": "VIDP has High disruption risk due to fog.",
                                    "reasons": ["Visibility 0.8 km and FG reported."],
                                    "recommendations": ["Check airline updates before travel."],
                                    "disclaimer": "METAR heuristics only; verify with airline.",
                                }
                            )
                        }
                    ]
                }
            }
        }

        res = generate_guidance(metar, risk, config=load_config(), bedrock_client=mock_bedrock)
        self.assertEqual(res["source"], "bedrock")
        self.assertEqual(res["airportCode"], "VIDP")
        self.assertIn("High disruption risk", res["summary"])
        sent_payload = mock_bedrock.converse.call_args.kwargs["messages"][0]["content"][0]["text"]
        self.assertNotIn("email", sent_payload.lower())
        self.assertNotIn("token", sent_payload.lower())

    def test_malformed_bedrock_json_falls_back(self) -> None:
        metar = _sample_metar()
        risk = assess_risk(metar, now=NOW)
        mock_bedrock = MagicMock()
        mock_bedrock.converse.return_value = {
            "output": {"message": {"content": [{"text": "not-json"}]}}
        }

        res = generate_guidance(metar, risk, config=load_config(), bedrock_client=mock_bedrock)
        self.assertEqual(res["source"], "deterministic")
        self.assertTrue(res["reasons"])
        self.assertTrue(res["recommendations"])

    def test_bedrock_failure_and_throttling_fallback(self) -> None:
        metar = _sample_metar()
        risk = assess_risk(metar, now=NOW)
        mock_bedrock = MagicMock()
        mock_bedrock.converse.side_effect = TimeoutError("Throttling / timeout")

        res = generate_guidance(metar, risk, config=load_config(), bedrock_client=mock_bedrock)
        self.assertEqual(res["source"], "deterministic")
        self.assertIn("airline", res["disclaimer"].lower())

    def test_stale_and_incomplete_fallback(self) -> None:
        stale_obs = (NOW - timedelta(minutes=180)).strftime("%Y-%m-%dT%H:%M:%SZ")
        metar = _sample_metar(observed_at=stale_obs, visibility_km=None)
        risk = assess_risk(metar, now=NOW)

        res = generate_guidance(metar, risk, config=load_config(), bedrock_client=None)
        self.assertEqual(res["source"], "deterministic")
        self.assertTrue(any("stale" in r.lower() for r in res["reasons"]))

    def test_guidance_endpoint_ignores_client_supplied_risk(self) -> None:
        metar = _sample_metar()
        mock_bedrock = MagicMock()
        mock_bedrock.converse.side_effect = RuntimeError("Bedrock unavailable")
        mock_storage = MagicMock()

        with patch("fogwatch.api_handler.fetch_metar", return_value=metar):
            resp = handler(
                {
                    "requestContext": {"http": {"method": "POST"}},
                    "rawPath": "/airports/VIDP/guidance",
                    "body": json.dumps({"riskScore": 0, "riskLevel": "Low"}),
                },
                storage=mock_storage,
                bedrock_client=mock_bedrock,
            )

        self.assertEqual(resp["statusCode"], 200)
        body = json.loads(resp["body"])
        self.assertEqual(body["source"], "deterministic")
        self.assertGreaterEqual(body["riskScore"], 75)
        self.assertEqual(body["riskLevel"], "Severe")

    def test_invalid_airport_on_guidance_endpoint(self) -> None:
        resp = handler(
            {
                "requestContext": {"http": {"method": "POST"}},
                "rawPath": "/airports/KJFK/guidance",
            },
            storage=MagicMock(),
            bedrock_client=MagicMock(),
        )
        self.assertEqual(resp["statusCode"], 400)

    def test_guidance_endpoint_success_and_weather_failure(self) -> None:
        metar = _sample_metar()
        mock_bedrock = MagicMock()
        mock_bedrock.converse.return_value = {
            "output": {
                "message": {
                    "content": [
                        {
                            "text": json.dumps(
                                {
                                    "summary": "VIDP has Severe risk due to fog.",
                                    "reasons": ["Visibility 0.8 km and FG."],
                                    "recommendations": ["Check airline updates."],
                                    "disclaimer": "METAR heuristic only.",
                                }
                            )
                        }
                    ]
                }
            }
        }
        with patch("fogwatch.api_handler.fetch_metar", return_value=metar):
            ok_resp = handler(
                {"requestContext": {"http": {"method": "POST"}}, "rawPath": "/airports/VIDP/guidance"},
                storage=MagicMock(),
                bedrock_client=mock_bedrock,
            )
        self.assertEqual(ok_resp["statusCode"], 200)
        ok_body = json.loads(ok_resp["body"])
        self.assertEqual(ok_body["source"], "bedrock")
        self.assertGreaterEqual(ok_body["riskScore"], 75)

        with patch("fogwatch.api_handler.fetch_metar", side_effect=WeatherFetchError("down")):
            err_resp = handler(
                {"requestContext": {"http": {"method": "POST"}}, "rawPath": "/airports/VIDP/guidance"},
                storage=MagicMock(),
                bedrock_client=mock_bedrock,
            )
        self.assertEqual(err_resp["statusCode"], 503)
        self.assertEqual(json.loads(err_resp["body"])["dataStatus"], "unavailable")

    def test_model_flight_claim_or_risk_override_falls_back(self) -> None:
        metar = _sample_metar()
        risk = assess_risk(metar, now=NOW)
        mock_bedrock = MagicMock()
        mock_bedrock.converse.return_value = {
            "output": {
                "message": {
                    "content": [
                        {
                            "text": json.dumps(
                                {
                                    "riskScore": 5,
                                    "summary": "Your flight will be delayed due to RVR.",
                                    "reasons": ["Fog present."],
                                    "recommendations": ["Wait at gate."],
                                    "disclaimer": "Disclaimer.",
                                }
                            )
                        }
                    ]
                }
            }
        }
        res = generate_guidance(metar, risk, config=load_config(), bedrock_client=mock_bedrock)
        self.assertEqual(res["source"], "deterministic")
        self.assertIn("airline", res["disclaimer"].lower())


if __name__ == "__main__":
    unittest.main()
