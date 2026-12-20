import json
import unittest
from unittest.mock import MagicMock

from fogwatch.api_handler import handler
from fogwatch.config import load_config
from fogwatch.notifications import (
    ensure_airport_topic,
    format_airport_alert_message,
    publish_airport_alert,
    subscribe_trip_email,
)
from fogwatch.storage import FogWatchStorage


class TestNotifications(unittest.TestCase):
    def test_topic_creation_and_reuse(self) -> None:
        mock_sns = MagicMock()
        mock_sns.create_topic.return_value = {
            "TopicArn": "arn:aws:sns:ap-south-1:123456789012:FogWatch-VIDP"
        }
        arn1 = ensure_airport_topic("vidp", config=load_config(), sns_client=mock_sns)
        arn2 = ensure_airport_topic("VIDP", config=load_config(), sns_client=mock_sns)
        self.assertEqual(arn1, arn2)
        self.assertTrue(arn1.endswith("FogWatch-VIDP"))
        self.assertEqual(mock_sns.create_topic.call_count, 2)
        mock_sns.create_topic.assert_called_with(Name="FogWatch-VIDP")

    def test_pending_confirmation_never_treated_as_confirmed(self) -> None:
        mock_sns = MagicMock()
        mock_sns.create_topic.return_value = {
            "TopicArn": "arn:aws:sns:ap-south-1:123:FogWatch-VIDP"
        }
        mock_sns.subscribe.return_value = {"SubscriptionArn": "pending confirmation"}

        res = subscribe_trip_email(
            "VIDP", "user@example.com", config=load_config(), sns_client=mock_sns
        )
        self.assertEqual(res["snsSubscriptionStatus"], "PENDING_CONFIRMATION")
        self.assertIsNone(res["snsSubscriptionArn"])

    def test_subscription_arn_without_verification_is_unknown(self) -> None:
        mock_sns = MagicMock()
        mock_sns.create_topic.return_value = {
            "TopicArn": "arn:aws:sns:ap-south-1:123:FogWatch-VIDP"
        }
        mock_sns.subscribe.return_value = {
            "SubscriptionArn": "arn:aws:sns:ap-south-1:123:FogWatch-VIDP:abc-123"
        }
        mock_sns.get_subscription_attributes.side_effect = RuntimeError("not verifiable")

        res = subscribe_trip_email(
            "VIDP", "user@example.com", config=load_config(), sns_client=mock_sns
        )
        self.assertEqual(res["snsSubscriptionStatus"], "UNKNOWN")
        self.assertIsNone(res["snsSubscriptionArn"])

    def test_post_trips_subscribes_and_hides_private_fields(self) -> None:
        trips_table = MagicMock()
        obs_table = MagicMock()
        dynamodb = MagicMock()
        dynamodb.Table.side_effect = lambda name: trips_table if "Trips" in name else obs_table
        storage = FogWatchStorage(config=load_config(), dynamodb_resource=dynamodb)

        mock_sns = MagicMock()
        mock_sns.create_topic.return_value = {
            "TopicArn": "arn:aws:sns:ap-south-1:123:FogWatch-VABB"
        }
        mock_sns.subscribe.return_value = {"SubscriptionArn": "PendingConfirmation"}

        resp = handler(
            {
                "requestContext": {"http": {"method": "POST"}},
                "rawPath": "/trips",
                "body": json.dumps(
                    {
                        "departureAirport": "VABB",
                        "arrivalAirport": "VIDP",
                        "email": "traveler@example.com",
                    }
                ),
            },
            storage=storage,
            sns_client=mock_sns,
        )
        self.assertEqual(resp["statusCode"], 201)
        body = json.loads(resp["body"])
        self.assertEqual(body["notificationStatus"], "PENDING_CONFIRMATION")
        self.assertIn("confirm", body["notificationMessage"].lower())
        self.assertIn("manageToken", body)
        for private_key in ("email", "snsSubscriptionArn", "snsSubscriptionStatus", "manageTokenHash"):
            self.assertNotIn(private_key, body["trip"])
        trips_table.put_item.assert_called_once()
        trips_table.update_item.assert_called_once()

        # Verify GET privacy (no email, subscription ARN/status, or manageToken)
        stored_item = trips_table.put_item.call_args.kwargs["Item"]
        trips_table.get_item.return_value = {"Item": stored_item}
        get_resp = handler(
            {"requestContext": {"http": {"method": "GET"}}, "rawPath": f"/trips/{stored_item['tripId']}"},
            storage=storage,
        )
        self.assertEqual(get_resp["statusCode"], 200)
        get_body = json.loads(get_resp["body"])
        for private_key in ("email", "snsSubscriptionArn", "snsSubscriptionStatus", "manageToken", "manageTokenHash"):
            self.assertNotIn(private_key, get_body)

    def test_alert_message_formatting_with_and_without_comparisons(self) -> None:
        subject, body = format_airport_alert_message(
            airport_code="VIDP",
            observed_at="2026-12-17T12:00:00Z",
            current_risk_score=58,
            current_risk_level="High",
            previous_risk_score=38,
            current_visibility_km=1.4,
            previous_visibility_km=3.8,
        )
        self.assertIn("VIDP", subject)
        self.assertIn("Risk increased from 38 to 58.", body)
        self.assertIn("Visibility fell from 3.8 km to 1.4 km.", body)
        self.assertIn("2026-12-17T12:00:00Z", body)
        self.assertIn("airline", body.lower())
        self.assertNotIn("manageToken", body)
        self.assertNotIn("X-Manage-Token", body)

        # Omit unavailable comparisons instead of inventing them
        _, body_no_vis = format_airport_alert_message(
            airport_code="VIDP",
            observed_at="2026-12-17T12:00:00Z",
            current_risk_score=58,
            current_risk_level="High",
            previous_risk_score=None,
            current_visibility_km=1.4,
            previous_visibility_km=None,
        )
        self.assertNotIn("Visibility fell", body_no_vis)
        self.assertNotIn("Risk increased", body_no_vis)

    def test_publish_airport_alert(self) -> None:
        mock_sns = MagicMock()
        mock_sns.create_topic.return_value = {
            "TopicArn": "arn:aws:sns:ap-south-1:123:FogWatch-VIDP"
        }
        mock_sns.publish.return_value = {"MessageId": "msg-123"}

        msg_id = publish_airport_alert(
            "VIDP",
            "FogWatch Alert: VIDP",
            "Alert body",
            config=load_config(),
            sns_client=mock_sns,
        )
        self.assertEqual(msg_id, "msg-123")
        mock_sns.publish.assert_called_once()

    def test_confirmed_subscription_and_sns_failure_handling(self) -> None:
        mock_sns = MagicMock()
        mock_sns.create_topic.return_value = {
            "TopicArn": "arn:aws:sns:ap-south-1:123:FogWatch-VIDP"
        }
        mock_sns.subscribe.return_value = {
            "SubscriptionArn": "arn:aws:sns:ap-south-1:123:FogWatch-VIDP:abc-123"
        }
        mock_sns.get_subscription_attributes.return_value = {
            "Attributes": {
                "SubscriptionArn": "arn:aws:sns:ap-south-1:123:FogWatch-VIDP:abc-123",
                "PendingConfirmation": "false",
            }
        }
        res = subscribe_trip_email(
            "VIDP", "user@example.com", config=load_config(), sns_client=mock_sns
        )
        self.assertEqual(res["snsSubscriptionStatus"], "CONFIRMED")
        self.assertEqual(
            res["snsSubscriptionArn"],
            "arn:aws:sns:ap-south-1:123:FogWatch-VIDP:abc-123",
        )

        trips_table = MagicMock()
        obs_table = MagicMock()
        dynamodb = MagicMock()
        dynamodb.Table.side_effect = lambda name: trips_table if "Trips" in name else obs_table
        storage = FogWatchStorage(config=load_config(), dynamodb_resource=dynamodb)

        # SNS failure preserves trip and returns 201 with manageToken + generic message
        failing_sns = MagicMock()
        failing_sns.create_topic.side_effect = RuntimeError("SNS down")
        resp = handler(
            {
                "requestContext": {"http": {"method": "POST"}},
                "rawPath": "/trips",
                "body": json.dumps(
                    {
                        "departureAirport": "VIDP",
                        "arrivalAirport": "VABB",
                        "email": "secret@example.com",
                    }
                ),
            },
            storage=storage,
            sns_client=failing_sns,
        )
        self.assertEqual(resp["statusCode"], 201)
        body = json.loads(resp["body"])
        self.assertIn("manageToken", body)
        self.assertEqual(body["notificationStatus"], "FAILED")
        self.assertIn("failed", body["notificationMessage"].lower())
        self.assertNotIn("secret@example.com", resp["body"])
        self.assertNotIn("snsSubscriptionArn", resp["body"])

        # DynamoDB creation failure returns 500 and never calls SNS
        trips_table.put_item.side_effect = RuntimeError("DDB down")
        mock_sns_unused = MagicMock()
        ddb_err_resp = handler(
            {
                "requestContext": {"http": {"method": "POST"}},
                "rawPath": "/trips",
                "body": json.dumps(
                    {
                        "departureAirport": "VIDP",
                        "arrivalAirport": "VABB",
                        "email": "secret@example.com",
                    }
                ),
            },
            storage=storage,
            sns_client=mock_sns_unused,
        )
        self.assertEqual(ddb_err_resp["statusCode"], 500)
        self.assertNotIn("secret@example.com", ddb_err_resp["body"])
        mock_sns_unused.create_topic.assert_not_called()


if __name__ == "__main__":
    unittest.main()
