from datetime import datetime, timezone
from decimal import Decimal
import json
import unittest
from unittest.mock import MagicMock, patch

from fogwatch.api_handler import handler
from fogwatch.config import load_config
from fogwatch.risk_engine import assess_risk
from fogwatch.storage import ClientError, FogWatchStorage, hash_manage_token
from fogwatch.weather import NormalizedMetar, WeatherFetchError


class _FakeConditionalError(ClientError):
    def __init__(self) -> None:
        super().__init__(
            {
                "Error": {
                    "Code": "ConditionalCheckFailedException",
                    "Message": "Exists"
                }
            },
            "PutItem"
        )
        self.response = {"Error": {"Code": "ConditionalCheckFailedException", "Message": "Exists"}}


def _make_mock_dynamodb() -> tuple[MagicMock, MagicMock, MagicMock]:
    trips_table = MagicMock()
    obs_table = MagicMock()
    dynamodb = MagicMock()

    def _table(name: str) -> MagicMock:
        return trips_table if "Trips" in name else obs_table

    dynamodb.Table.side_effect = _table
    return dynamodb, trips_table, obs_table


class TestStorageAndApi(unittest.TestCase):
    def test_trip_creation_arrival_airport_and_privacy(self) -> None:
        dynamodb, trips_table, _ = _make_mock_dynamodb()
        storage = FogWatchStorage(config=load_config(), dynamodb_resource=dynamodb)
        mock_sns = MagicMock()
        mock_sns.create_topic.return_value = {"TopicArn": "arn:aws:sns:ap-south-1:123:FogWatch-VIDP"}
        mock_sns.subscribe.return_value = {"SubscriptionArn": "pending confirmation"}

        resp = handler(
            {
                "requestContext": {"http": {"method": "POST"}},
                "rawPath": "/trips",
                "body": json.dumps(
                    {
                        "departureAirport": "vidp",
                        "arrivalAirport": "vabb",
                        "email": "Passenger@Example.com",
                        "flightNumber": "ai101",
                        "flightDate": "2026-12-20",
                    }
                ),
            },
            storage=storage,
            sns_client=mock_sns,
        )
        self.assertEqual(resp["statusCode"], 201)
        body = json.loads(resp["body"])
        self.assertIn("manageToken", body)
        self.assertEqual(body["trip"]["departureAirport"], "VIDP")
        self.assertEqual(body["trip"]["arrivalAirport"], "VABB")
        self.assertNotIn("email", body["trip"])
        self.assertNotIn("manageTokenHash", body["trip"])

        stored_item = trips_table.put_item.call_args.kwargs["Item"]
        self.assertEqual(stored_item["arrivalAirport"], "VABB")
        self.assertEqual(stored_item["email"], "passenger@example.com")
        self.assertEqual(
            stored_item["manageTokenHash"], hash_manage_token(body["manageToken"])
        )

        # Public GET must not expose email or manageTokenHash
        trips_table.get_item.return_value = {"Item": stored_item}
        get_resp = handler(
            {
                "requestContext": {"http": {"method": "GET"}},
                "rawPath": f"/trips/{stored_item['tripId']}",
            },
            storage=storage,
        )
        self.assertEqual(get_resp["statusCode"], 200)
        get_body = json.loads(get_resp["body"])
        self.assertEqual(get_body["arrivalAirport"], "VABB")
        self.assertNotIn("email", get_body)
        self.assertNotIn("manageToken", get_body)
        self.assertNotIn("manageTokenHash", get_body)

    def test_trip_deletion_authorization(self) -> None:
        dynamodb, trips_table, _ = _make_mock_dynamodb()
        storage = FogWatchStorage(config=load_config(), dynamodb_resource=dynamodb)
        token = "secret-token-value"
        trips_table.get_item.return_value = {
            "Item": {
                "tripId": "trip123",
                "departureAirport": "VIDP",
                "arrivalAirport": "VOBL",
                "manageTokenHash": hash_manage_token(token),
            }
        }

        missing = handler(
            {"requestContext": {"http": {"method": "DELETE"}}, "rawPath": "/trips/trip123"},
            storage=storage,
        )
        self.assertEqual(missing["statusCode"], 401)

        wrong = handler(
            {
                "requestContext": {"http": {"method": "DELETE"}},
                "rawPath": "/trips/trip123",
                "headers": {"X-Manage-Token": "wrong"},
            },
            storage=storage,
        )
        self.assertEqual(wrong["statusCode"], 403)

        ok = handler(
            {
                "requestContext": {"http": {"method": "DELETE"}},
                "rawPath": "/trips/trip123",
                "headers": {"x-manage-token": token},
            },
            storage=storage,
        )
        self.assertEqual(ok["statusCode"], 200)
        trips_table.delete_item.assert_called_once_with(Key={"tripId": "trip123"})

    def test_gsi_pagination_and_history_pagination(self) -> None:
        dynamodb, trips_table, obs_table = _make_mock_dynamodb()
        storage = FogWatchStorage(config=load_config(), dynamodb_resource=dynamodb)

        trips_table.query.side_effect = [
            {"Items": [{"tripId": "t1"}], "LastEvaluatedKey": {"tripId": "t1"}},
            {"Items": [{"tripId": "t2"}]},
        ]
        due = storage.query_due_active_trips("2026-12-17T12:00:00Z")
        self.assertEqual([t["tripId"] for t in due], ["t1", "t2"])
        self.assertEqual(trips_table.query.call_count, 2)

        obs_table.query.side_effect = [
            {
                "Items": [{"airportCode": "VIDP", "observedAt": "2026-12-17T12:00:00Z", "riskScore": Decimal("40")}],
                "LastEvaluatedKey": {"airportCode": "VIDP", "observedAt": "2026-12-17T12:00:00Z"},
            },
            {
                "Items": [{"airportCode": "VIDP", "observedAt": "2026-12-17T11:30:00Z", "riskScore": Decimal("25")}],
            },
        ]
        history = storage.get_airport_history("VIDP", limit=10)
        self.assertEqual(len(history), 2)
        self.assertEqual(history[0]["riskScore"], 40)

    def test_distinct_observation_conditional_write(self) -> None:
        dynamodb, _, obs_table = _make_mock_dynamodb()
        storage = FogWatchStorage(config=load_config(), dynamodb_resource=dynamodb)
        metar = NormalizedMetar(
            airport_code="VIDP",
            observed_at="2026-12-17T12:00:00Z",
            visibility_km=1.2,
            weather="BR",
            cloud_ceiling_ft=500,
            sky_clear=False,
            wind_speed_kt=5.0,
            wind_gust_kt=None,
            raw_metar="VIDP 171200Z",
        )
        risk = assess_risk(metar, now=datetime(2026, 12, 17, 12, 15, tzinfo=timezone.utc))

        obs_table.put_item.side_effect = [
            {},
            _FakeConditionalError(),
        ]
        self.assertTrue(storage.save_distinct_observation(metar, risk))
        self.assertFalse(storage.save_distinct_observation(metar, risk))

    def test_api_routing_and_weather_failure(self) -> None:
        dynamodb, _, obs_table = _make_mock_dynamodb()
        obs_table.query.return_value = {"Items": []}
        storage = FogWatchStorage(config=load_config(), dynamodb_resource=dynamodb)

        health = handler({"rawPath": "/health"}, storage=storage)
        self.assertEqual(health["statusCode"], 200)

        airports = handler({"rawPath": "/airports"}, storage=storage)
        self.assertEqual(airports["statusCode"], 200)
        self.assertEqual(len(json.loads(airports["body"])["airports"]), 7)

        bad_airport = handler({"rawPath": "/airports/KJFK/weather"}, storage=storage)
        self.assertEqual(bad_airport["statusCode"], 400)

        with patch("fogwatch.api_handler.fetch_metar", side_effect=WeatherFetchError("down")):
            unavail = handler({"rawPath": "/airports/VIDP/weather"}, storage=storage)
            self.assertEqual(unavail["statusCode"], 503)
            self.assertEqual(json.loads(unavail["body"])["dataStatus"], "unavailable")

        not_found = handler({"rawPath": "/unknown"}, storage=storage)
        self.assertEqual(not_found["statusCode"], 404)


if __name__ == "__main__":
    unittest.main()
