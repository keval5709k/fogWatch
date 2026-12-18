"""DynamoDB storage repository for FogWatchTrips and FogWatchObservations."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import hmac
import secrets
from typing import Any, Optional
import uuid

try:
    import boto3
    from boto3.dynamodb.conditions import Key
    from botocore.exceptions import ClientError
except ImportError:  # Allows running mocked unit tests without local boto3 installed
    boto3 = None  # type: ignore[assignment]
    ClientError = Exception  # type: ignore[assignment,misc]

    class _MockCondition:
        def __init__(self, expr: Any) -> None:
            self.expr = expr

        def __and__(self, other: "_MockCondition") -> "_MockCondition":
            return _MockCondition(("and", self.expr, other.expr))

    class _MockKey:
        def __init__(self, name: str) -> None:
            self.name = name

        def eq(self, value: Any) -> _MockCondition:
            return _MockCondition((self.name, "eq", value))

        def lte(self, value: Any) -> _MockCondition:
            return _MockCondition((self.name, "lte", value))

    Key = _MockKey  # type: ignore[assignment,misc]

from fogwatch.config import Config, load_config
from fogwatch.risk_engine import RiskAssessment
from fogwatch.weather import NormalizedMetar

OBSERVATION_RETENTION_DAYS = 7
TRIP_RETENTION_DAYS = 7
STATUS_NEXT_CHECK_GSI = "status-nextCheckAt-index"


def _to_decimal(value: Optional[float]) -> Optional[Decimal]:
    if value is None:
        return None
    return Decimal(str(value))


def _from_dynamodb(obj: Any) -> Any:
    if isinstance(obj, list):
        return [_from_dynamodb(v) for v in obj]
    if isinstance(obj, dict):
        return {k: _from_dynamodb(v) for k, v in obj.items()}
    if isinstance(obj, Decimal):
        return int(obj) if obj % 1 == 0 else float(obj)
    return obj


def hash_manage_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def to_public_trip(item: dict[str, Any]) -> dict[str, Any]:
    """Strip private fields (email, manageTokenHash, SNS details) from trip."""
    public: dict[str, Any] = {
        "tripId": item["tripId"],
        "departureAirport": item["departureAirport"],
        "arrivalAirport": item["arrivalAirport"],
        "status": item["status"],
        "createdAt": item["createdAt"],
    }
    if item.get("flightNumber"):
        public["flightNumber"] = item["flightNumber"]
    if item.get("flightDate"):
        public["flightDate"] = item["flightDate"]
    return public


class FogWatchStorage:
    """DynamoDB persistence for observations and monitored trips."""

    def __init__(
        self,
        config: Optional[Config] = None,
        dynamodb_resource: Optional[Any] = None,
    ) -> None:
        self.config = config or load_config()
        if dynamodb_resource is not None:
            self.dynamodb = dynamodb_resource
        elif boto3 is not None:
            self.dynamodb = boto3.resource("dynamodb", region_name=self.config.aws_region)
        else:
            raise RuntimeError("boto3 is required when dynamodb_resource is not provided.")
        self.trips_table = self.dynamodb.Table(self.config.trips_table_name)
        self.observations_table = self.dynamodb.Table(self.config.observations_table_name)

    def save_distinct_observation(
        self,
        metar: NormalizedMetar,
        risk: RiskAssessment,
        now: Optional[datetime] = None,
    ) -> bool:
        """Persist observation only if (airportCode, observedAt) does not already exist."""
        if not metar.observed_at or risk.risk_score is None or risk.risk_level is None:
            return False

        ref_now = now or datetime.now(timezone.utc)
        expires_at = int((ref_now + timedelta(days=OBSERVATION_RETENTION_DAYS)).timestamp())

        item: dict[str, Any] = {
            "airportCode": metar.airport_code,
            "observedAt": metar.observed_at,
            "visibility": _to_decimal(metar.visibility_km),
            "weather": metar.weather,
            "cloudCeiling": metar.cloud_ceiling_ft,
            "windSpeed": _to_decimal(metar.wind_speed_kt),
            "windGust": _to_decimal(metar.wind_gust_kt),
            "riskScore": risk.risk_score,
            "riskLevel": risk.risk_level,
            "rawMetar": metar.raw_metar,
            "dataStatus": risk.data_status,
            "expiresAt": expires_at,
        }

        try:
            self.observations_table.put_item(
                Item=item,
                ConditionExpression="attribute_not_exists(airportCode) AND attribute_not_exists(observedAt)",
            )
            return True
        except ClientError as exc:
            resp = getattr(exc, "response", None)
            if isinstance(resp, dict) and resp.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
                return False
            raise

    def get_airport_history(
        self, airport_code: str, limit: int = 48
    ) -> list[dict[str, Any]]:
        """Query historical observations for an airport with DynamoDB pagination."""
        items: list[dict[str, Any]] = []
        kwargs: dict[str, Any] = {
            "KeyConditionExpression": Key("airportCode").eq(airport_code),
            "ScanIndexForward": False,
            "Limit": limit,
        }

        while len(items) < limit:
            resp = self.observations_table.query(**kwargs)
            batch = resp.get("Items", [])
            items.extend(_from_dynamodb(i) for i in batch)
            last_key = resp.get("LastEvaluatedKey")
            if not last_key:
                break
            kwargs["ExclusiveStartKey"] = last_key
            kwargs["Limit"] = max(1, limit - len(items))

        return items[:limit]

    def create_trip(
        self,
        validated_payload: dict[str, str],
        now: Optional[datetime] = None,
        sns_subscription_arn: Optional[str] = None,
        sns_subscription_status: str = "NOT_SUBSCRIBED",
    ) -> tuple[dict[str, Any], str]:
        """Create a trip record, returning (public_trip, raw_manage_token)."""
        ref_now = now or datetime.now(timezone.utc)
        created_at = ref_now.strftime("%Y-%m-%dT%H:%M:%SZ")
        next_check_at = (ref_now + timedelta(minutes=15)).strftime("%Y-%m-%dT%H:%M:%SZ")
        expires_at = int((ref_now + timedelta(days=TRIP_RETENTION_DAYS)).timestamp())

        trip_id = uuid.uuid4().hex
        manage_token = secrets.token_urlsafe(32)

        item: dict[str, Any] = {
            "tripId": trip_id,
            "departureAirport": validated_payload["departureAirport"],
            "arrivalAirport": validated_payload["arrivalAirport"],
            "email": validated_payload["email"],
            "status": "ACTIVE",
            "manageTokenHash": hash_manage_token(manage_token),
            "snsSubscriptionArn": sns_subscription_arn,
            "snsSubscriptionStatus": sns_subscription_status,
            "nextCheckAt": next_check_at,
            "lastAlertLevel": None,
            "lastAlertAt": None,
            "createdAt": created_at,
            "expiresAt": expires_at,
        }
        if "flightNumber" in validated_payload:
            item["flightNumber"] = validated_payload["flightNumber"]
        if "flightDate" in validated_payload:
            item["flightDate"] = validated_payload["flightDate"]

        self.trips_table.put_item(Item=item)
        return to_public_trip(item), manage_token

    def update_trip_sns_subscription(
        self,
        trip_id: str,
        sns_subscription_arn: Optional[str],
        sns_subscription_status: str,
    ) -> None:
        """Update internal SNS subscription ARN and status on an existing trip."""
        self.trips_table.update_item(
            Key={"tripId": trip_id},
            UpdateExpression="SET snsSubscriptionArn = :arn, snsSubscriptionStatus = :status",
            ExpressionAttributeValues={
                ":arn": sns_subscription_arn,
                ":status": sns_subscription_status,
            },
        )

    def get_trip(self, trip_id: str) -> Optional[dict[str, Any]]:
        """Retrieve a trip by ID without exposing private fields."""
        resp = self.trips_table.get_item(Key={"tripId": trip_id})
        item = resp.get("Item")
        if not item:
            return None
        return to_public_trip(_from_dynamodb(item))

    def delete_trip(self, trip_id: str, manage_token: str) -> Optional[bool]:
        """Verify SHA-256 manage token and delete trip. Returns None if not found."""
        resp = self.trips_table.get_item(Key={"tripId": trip_id})
        item = resp.get("Item")
        if not item:
            return None

        expected_hash = item.get("manageTokenHash", "")
        provided_hash = hash_manage_token(manage_token)
        if not hmac.compare_digest(expected_hash, provided_hash):
            raise PermissionError("Invalid management token.")

        self.trips_table.delete_item(Key={"tripId": trip_id})
        return True

    def query_due_active_trips(self, now_iso: str) -> list[dict[str, Any]]:
        """Query due ACTIVE trips via status-nextCheckAt-index GSI with pagination."""
        items: list[dict[str, Any]] = []
        kwargs: dict[str, Any] = {
            "IndexName": STATUS_NEXT_CHECK_GSI,
            "KeyConditionExpression": Key("status").eq("ACTIVE")
            & Key("nextCheckAt").lte(now_iso),
        }

        while True:
            resp = self.trips_table.query(**kwargs)
            items.extend(_from_dynamodb(i) for i in resp.get("Items", []))
            last_key = resp.get("LastEvaluatedKey")
            if not last_key:
                break
            kwargs["ExclusiveStartKey"] = last_key

        return items

    def update_trip_next_check(self, trip_id: str, next_check_at: str) -> bool:
        """Advance nextCheckAt only if the trip still exists and is ACTIVE."""
        try:
            self.trips_table.update_item(
                Key={"tripId": trip_id},
                UpdateExpression="SET nextCheckAt = :next",
                ConditionExpression="attribute_exists(tripId) AND #st = :active",
                ExpressionAttributeNames={"#st": "status"},
                ExpressionAttributeValues={":next": next_check_at, ":active": "ACTIVE"},
            )
            return True
        except ClientError as exc:
            resp = getattr(exc, "response", None)
            if (
                isinstance(resp, dict)
                and resp.get("Error", {}).get("Code") == "ConditionalCheckFailedException"
            ):
                return False
            raise

    def get_latest_alert_state(self, airport_code: str) -> Optional[dict[str, Any]]:
        """Retrieve latest alert cooldown metadata for an airport."""
        resp = self.observations_table.get_item(
            Key={"airportCode": f"ALERT_LATEST#{airport_code}", "observedAt": "STATE"}
        )
        item = resp.get("Item")
        return _from_dynamodb(item) if item else None

    def claim_alert_delivery(
        self,
        airport_code: str,
        observed_at: str,
        now: datetime,
        lease_seconds: int = 300,
    ) -> bool:
        """Atomically claim alert delivery if unclaimed, FAILED, or IN_PROGRESS lease expired."""
        expires_at = int((now + timedelta(days=OBSERVATION_RETENTION_DAYS)).timestamp())
        lease_cutoff = (now - timedelta(seconds=lease_seconds)).strftime("%Y-%m-%dT%H:%M:%SZ")
        try:
            self.observations_table.put_item(
                Item={
                    "airportCode": f"ALERT#{airport_code}",
                    "observedAt": observed_at,
                    "deliveryStatus": "IN_PROGRESS",
                    "claimedAt": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "expiresAt": expires_at,
                },
                ConditionExpression=(
                    "(attribute_not_exists(airportCode) AND attribute_not_exists(observedAt)) "
                    "OR deliveryStatus = :failed "
                    "OR (deliveryStatus = :in_progress AND claimedAt <= :cutoff)"
                ),
                ExpressionAttributeValues={
                    ":failed": "FAILED",
                    ":in_progress": "IN_PROGRESS",
                    ":cutoff": lease_cutoff,
                },
            )
            return True
        except ClientError as exc:
            resp = getattr(exc, "response", None)
            if isinstance(resp, dict) and resp.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
                return False
            raise

    def mark_alert_failed(self, airport_code: str, observed_at: str) -> None:
        """Mark alert delivery as FAILED so subsequent retries can recover."""
        self.observations_table.update_item(
            Key={"airportCode": f"ALERT#{airport_code}", "observedAt": observed_at},
            UpdateExpression="SET deliveryStatus = :failed",
            ExpressionAttributeValues={":failed": "FAILED"},
        )

    def mark_alert_sent(
        self, airport_code: str, observed_at: str, risk_level: str, now: datetime
    ) -> None:
        """Mark alert delivery SENT and best-effort update airport cooldown state."""
        sent_at = now.strftime("%Y-%m-%dT%H:%M:%SZ")
        expires_at = int((now + timedelta(days=OBSERVATION_RETENTION_DAYS)).timestamp())
        self.observations_table.update_item(
            Key={"airportCode": f"ALERT#{airport_code}", "observedAt": observed_at},
            UpdateExpression="SET deliveryStatus = :sent, sentAt = :sent_at",
            ExpressionAttributeValues={":sent": "SENT", ":sent_at": sent_at},
        )
        try:
            self.observations_table.put_item(
                Item={
                    "airportCode": f"ALERT_LATEST#{airport_code}",
                    "observedAt": "STATE",
                    "lastAlertAt": sent_at,
                    "lastAlertLevel": risk_level,
                    "lastObservedAt": observed_at,
                    "expiresAt": expires_at,
                }
            )
        except Exception:
            # Cooldown-state write failure must not revert confirmed SENT delivery
            pass
