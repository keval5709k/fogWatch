from datetime import datetime, timedelta, timezone
import unittest
from unittest.mock import MagicMock

from fogwatch.config import load_config
from fogwatch.monitor_handler import handler
from fogwatch.storage import ClientError, FogWatchStorage
from fogwatch.weather import NormalizedMetar, WeatherFetchError

NOW = datetime(2026, 12, 18, 6, 0, tzinfo=timezone.utc)
OBS_TS = "2026-12-18T05:45:00Z"


class _CondFailed(ClientError):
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


def _make_storage() -> tuple[FogWatchStorage, MagicMock, MagicMock]:
    trips_table = MagicMock()
    obs_table = MagicMock()
    dynamodb = MagicMock()
    dynamodb.Table.side_effect = lambda name: trips_table if "Trips" in name else obs_table
    return FogWatchStorage(config=load_config(), dynamodb_resource=dynamodb), trips_table, obs_table


def _metar(
    code: str = "VIDP",
    obs_at: str = OBS_TS,
    vis_km: float | None = 0.8,
    wx: str | None = "FG",
    ceil_ft: int | None = 200,
    sky_clear: bool = False,
) -> NormalizedMetar:
    return NormalizedMetar(
        airport_code=code,
        observed_at=obs_at,
        visibility_km=vis_km,
        weather=wx,
        cloud_ceiling_ft=ceil_ft,
        sky_clear=sky_clear,
        wind_speed_kt=5.0,
        wind_gust_kt=None,
        raw_metar=f"{code} 180545Z",
    )


class TestMonitorHandler(unittest.TestCase):
    def test_gsi_pagination_shared_airport_single_fetch_and_single_alert(self) -> None:
        storage, trips_table, obs_table = _make_storage()
        trips_table.query.side_effect = [
            {
                "Items": [{"tripId": "t1", "departureAirport": "VIDP"}],
                "LastEvaluatedKey": {"tripId": "t1"},
            },
            {
                "Items": [{"tripId": "t2", "departureAirport": "VIDP"}],
            },
        ]
        obs_table.query.return_value = {
            "Items": [
                {
                    "airportCode": "VIDP",
                    "observedAt": "2026-12-18T05:15:00Z",
                    "riskScore": 20,
                    "riskLevel": "Low",
                    "visibility": 4.0,
                }
            ]
        }
        obs_table.get_item.return_value = {}
        mock_sns = MagicMock()
        mock_sns.create_topic.return_value = {"TopicArn": "arn:aws:sns:ap-south-1:123:FogWatch-VIDP"}
        mock_sns.publish.return_value = {"MessageId": "m1"}
        fetcher = MagicMock(return_value=_metar())

        res = handler({}, storage=storage, sns_client=mock_sns, weather_fetcher=fetcher, now=NOW)
        self.assertEqual(res["checkedAirports"], 1)
        self.assertEqual(res["alertsPublished"], 1)
        self.assertEqual(res["updatedTrips"], 2)
        fetcher.assert_called_once()
        mock_sns.publish.assert_called_once()
        self.assertEqual(trips_table.update_item.call_count, 2)

    def test_duplicate_invocation_and_conditional_claim_prevents_duplicate_alert(self) -> None:
        storage, trips_table, obs_table = _make_storage()
        trips_table.query.return_value = {"Items": [{"tripId": "t1", "departureAirport": "VIDP"}]}
        obs_table.query.return_value = {"Items": []}
        obs_table.get_item.return_value = {}
        # Second put_item is claim_alert_delivery failing conditional check
        obs_table.put_item.side_effect = [{}, _CondFailed()]

        mock_sns = MagicMock()
        res = handler(
            {},
            storage=storage,
            sns_client=mock_sns,
            weather_fetcher=lambda c, cfg: _metar(c),
            now=NOW,
        )
        self.assertEqual(res["alertsPublished"], 0)
        self.assertEqual(res["updatedTrips"], 1)
        mock_sns.publish.assert_not_called()

    def test_cooldown_and_severe_escalation_exception(self) -> None:
        storage, trips_table, obs_table = _make_storage()
        trips_table.query.return_value = {"Items": [{"tripId": "t1", "departureAirport": "VIDP"}]}
        obs_table.query.return_value = {
            "Items": [{"airportCode": "VIDP", "observedAt": "2026-12-18T05:00:00Z", "riskScore": 35, "riskLevel": "Moderate"}]
        }
        # Within 60-min cooldown, High level suppressed
        obs_table.get_item.return_value = {
            "Item": {
                "airportCode": "ALERT_LATEST#VIDP",
                "observedAt": "STATE",
                "lastAlertAt": (NOW - timedelta(minutes=30)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "lastAlertLevel": "High",
            }
        }
        mock_sns = MagicMock()
        mock_sns.create_topic.return_value = {"TopicArn": "arn:aws:sns:ap-south-1:123:FogWatch-VIDP"}

        # High (vis 1.2 + BR 12 + ceil 15 = 55) suppressed during cooldown
        res_suppressed = handler(
            {},
            storage=storage,
            sns_client=mock_sns,
            weather_fetcher=lambda c, cfg: _metar(c, vis_km=1.2, wx="BR", ceil_ft=300),
            now=NOW,
        )
        self.assertEqual(res_suppressed["alertsPublished"], 0)

        # Severe escalation exception (FG + low vis + low ceil >= 75) fires during cooldown
        res_severe = handler(
            {},
            storage=storage,
            sns_client=mock_sns,
            weather_fetcher=lambda c, cfg: _metar(c, vis_km=0.3, wx="FG", ceil_ft=100),
            now=NOW,
        )
        self.assertEqual(res_severe["alertsPublished"], 1)

    def test_stale_and_incomplete_weather_never_alert(self) -> None:
        storage, trips_table, obs_table = _make_storage()
        trips_table.query.return_value = {"Items": [{"tripId": "t1", "departureAirport": "VIDP"}]}
        mock_sns = MagicMock()

        stale_obs = (NOW - timedelta(minutes=180)).strftime("%Y-%m-%dT%H:%M:%SZ")
        res_stale = handler(
            {},
            storage=storage,
            sns_client=mock_sns,
            weather_fetcher=lambda c, cfg: _metar(c, obs_at=stale_obs),
            now=NOW,
        )
        self.assertEqual(res_stale["alertsPublished"], 0)
        self.assertEqual(res_stale["updatedTrips"], 1)
        mock_sns.publish.assert_not_called()

        # Incomplete (missing visibility)
        res_inc = handler(
            {},
            storage=storage,
            sns_client=mock_sns,
            weather_fetcher=lambda c, cfg: _metar(c, vis_km=None),
            now=NOW,
        )
        self.assertEqual(res_inc["alertsPublished"], 0)
        mock_sns.publish.assert_not_called()

    def test_sns_failure_marks_failed_and_recovers_on_retry(self) -> None:
        storage, trips_table, obs_table = _make_storage()
        trips_table.query.return_value = {"Items": [{"tripId": "t1", "departureAirport": "VIDP"}]}
        obs_table.query.return_value = {"Items": []}
        obs_table.get_item.return_value = {}

        mock_sns = MagicMock()
        mock_sns.create_topic.return_value = {"TopicArn": "arn:aws:sns:ap-south-1:123:FogWatch-VIDP"}
        mock_sns.publish.side_effect = [RuntimeError("SNS transient"), {"MessageId": "m-retry"}]

        # First run: SNS fails -> marks FAILED, does not advance nextCheckAt
        res1 = handler(
            {},
            storage=storage,
            sns_client=mock_sns,
            weather_fetcher=lambda c, cfg: _metar(c),
            now=NOW,
        )
        self.assertEqual(res1["alertsPublished"], 0)
        self.assertEqual(res1["failedAirports"], ["VIDP"])
        self.assertEqual(res1["updatedTrips"], 0)
        self.assertEqual(
            obs_table.update_item.call_args.kwargs["ExpressionAttributeValues"][":failed"],
            "FAILED",
        )

        # Retry run: succeeds -> marks SENT and advances nextCheckAt
        res2 = handler(
            {},
            storage=storage,
            sns_client=mock_sns,
            weather_fetcher=lambda c, cfg: _metar(c),
            now=NOW,
        )
        self.assertEqual(res2["alertsPublished"], 1)
        self.assertEqual(res2["updatedTrips"], 1)

    def test_failure_isolation_between_airports(self) -> None:
        storage, trips_table, obs_table = _make_storage()
        trips_table.query.return_value = {
            "Items": [
                {"tripId": "t1", "departureAirport": "VIDP"},
                {"tripId": "t2", "departureAirport": "VABB"},
            ]
        }
        obs_table.query.return_value = {"Items": []}
        obs_table.get_item.return_value = {}

        def _fetch(code: str, cfg: object) -> NormalizedMetar:
            if code == "VIDP":
                raise WeatherFetchError("VIDP timeout")
            return _metar("VABB", vis_km=16.09, wx=None, ceil_ft=None, sky_clear=True)

        res = handler({}, storage=storage, sns_client=MagicMock(), weather_fetcher=_fetch, now=NOW)
        self.assertEqual(res["failedAirports"], ["VIDP"])
        self.assertEqual(res["checkedAirports"], 1)
        self.assertEqual(res["updatedTrips"], 1)

    def test_abandoned_in_progress_lease_recovery_and_unexpired_block(self) -> None:
        storage, _, obs_table = _make_storage()
        # Unexpired claim -> ConditionalCheckFailedException -> returns False
        obs_table.put_item.side_effect = [_CondFailed(), {}]
        self.assertFalse(storage.claim_alert_delivery("VIDP", OBS_TS, NOW))
        # Expired claim -> condition allows overwrite -> returns True
        self.assertTrue(storage.claim_alert_delivery("VIDP", OBS_TS, NOW))
        cond_expr = obs_table.put_item.call_args.kwargs["ConditionExpression"]
        self.assertIn("claimedAt <= :cutoff", cond_expr)

    def test_cooldown_write_failure_does_not_revert_sent_to_failed(self) -> None:
        storage, trips_table, obs_table = _make_storage()
        trips_table.query.return_value = {"Items": [{"tripId": "t1", "departureAirport": "VIDP"}]}
        obs_table.query.return_value = {"Items": []}
        obs_table.get_item.return_value = {}
        # 1st put_item: save_distinct_observation, 2nd: claim_alert_delivery, 3rd: ALERT_LATEST cooldown fails
        obs_table.put_item.side_effect = [{}, {}, RuntimeError("Cooldown write failed")]

        mock_sns = MagicMock()
        mock_sns.create_topic.return_value = {"TopicArn": "arn:aws:sns:ap-south-1:123:FogWatch-VIDP"}
        mock_sns.publish.return_value = {"MessageId": "m-sent"}

        res = handler(
            {},
            storage=storage,
            sns_client=mock_sns,
            weather_fetcher=lambda c, cfg: _metar(c),
            now=NOW,
        )
        self.assertEqual(res["alertsPublished"], 1)
        self.assertEqual(res["failedAirports"], [])
        self.assertEqual(res["updatedTrips"], 1)
        # Only SENT update_item was called; FAILED was never written
        self.assertEqual(obs_table.update_item.call_count, 1)
        self.assertEqual(
            obs_table.update_item.call_args.kwargs["ExpressionAttributeValues"][":sent"],
            "SENT",
        )

    def test_update_trip_next_check_skips_deleted_or_inactive_trips(self) -> None:
        storage, trips_table, _ = _make_storage()
        trips_table.update_item.side_effect = [_CondFailed(), {}]
        self.assertFalse(storage.update_trip_next_check("deleted-id", "2026-12-18T06:15:00Z"))
        self.assertTrue(storage.update_trip_next_check("active-id", "2026-12-18T06:15:00Z"))
        cond = trips_table.update_item.call_args.kwargs["ConditionExpression"]
        self.assertIn("attribute_exists(tripId)", cond)
        self.assertIn("#st = :active", cond)


if __name__ == "__main__":
    unittest.main()
