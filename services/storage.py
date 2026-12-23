"""Storage abstraction supporting Amazon DynamoDB (EC2/IAM) and local JSON demo mode."""

from datetime import datetime, timezone
from decimal import Decimal
import json
import threading
import uuid
import boto3
from boto3.dynamodb.conditions import Attr, Key
from config import Config

_store_lock = threading.Lock()


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def _to_dynamo_value(val):
    if isinstance(val, float):
        return Decimal(str(val))
    if isinstance(val, dict):
        return {k: _to_dynamo_value(v) for k, v in val.items()}
    if isinstance(val, list):
        return [_to_dynamo_value(v) for v in val]
    return val


def _from_dynamo_value(val):
    if isinstance(val, Decimal):
        return int(val) if val % 1 == 0 else float(val)
    if isinstance(val, dict):
        return {k: _from_dynamo_value(v) for k, v in val.items()}
    if isinstance(val, list):
        return [_from_dynamo_value(v) for v in val]
    return val


class LocalStore:
    def __init__(self):
        Config.DATA_DIR.mkdir(parents=True, exist_ok=True)
        if not Config.LOCAL_STORE_PATH.exists():
            self._write({"users": {}, "bookings": {}})

    def _read(self) -> dict:
        try:
            return json.loads(Config.LOCAL_STORE_PATH.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return {"users": {}, "bookings": {}}

    def _write(self, data: dict):
        Config.LOCAL_STORE_PATH.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def get_user(self, email: str):
        with _store_lock:
            return self._read()["users"].get(email.lower())

    def create_user(self, name: str, email: str, password_hash: str) -> dict:
        email = email.lower()
        user = {
            "email": email,
            "name": name,
            "password_hash": password_hash,
            "created_at": _utc_now(),
        }
        with _store_lock:
            data = self._read()
            data["users"][email] = user
            self._write(data)
        return user

    def create_booking(self, booking: dict) -> dict:
        email = booking["user_email"].lower()
        booking = dict(booking)
        booking["user_email"] = email
        booking["booking_id"] = booking.get("booking_id") or f"TG-{uuid.uuid4().hex[:8].upper()}"
        booking["created_at"] = booking.get("created_at") or _utc_now()
        with _store_lock:
            data = self._read()
            user_bookings = data["bookings"].setdefault(email, [])
            user_bookings.insert(0, booking)
            self._write(data)
        return booking

    def get_bookings_for_user(self, email: str) -> list[dict]:
        with _store_lock:
            return list(self._read()["bookings"].get(email.lower(), []))

    def get_booking(self, email: str, booking_id: str):
        for booking in self.get_bookings_for_user(email):
            if booking["booking_id"] == booking_id:
                return booking
        return None

    def cancel_booking(self, email: str, booking_id: str):
        email = email.lower()
        with _store_lock:
            data = self._read()
            for booking in data["bookings"].get(email, []):
                if booking["booking_id"] == booking_id:
                    booking["status"] = "Cancelled"
                    booking["cancelled_at"] = _utc_now()
                    self._write(data)
                    return dict(booking)
        return None

    def get_booked_seats(self, item_id: str, travel_date: str) -> set[str]:
        seats = set()
        with _store_lock:
            data = self._read()
            for user_bookings in data["bookings"].values():
                for booking in user_bookings:
                    if (
                        booking.get("service_type") == "bus"
                        and booking.get("item_id") == item_id
                        and booking.get("travel_date") == travel_date
                        and booking.get("status") == "Confirmed"
                    ):
                        seats.update(booking.get("seats", []))
        return seats


class DynamoDBStore:
    def __init__(self):
        self.dynamodb = boto3.resource("dynamodb", region_name=Config.AWS_REGION)
        self.users_table = self.dynamodb.Table(Config.USERS_TABLE)
        self.bookings_table = self.dynamodb.Table(Config.BOOKINGS_TABLE)

    def get_user(self, email: str):
        resp = self.users_table.get_item(Key={"email": email.lower()})
        item = resp.get("Item")
        return _from_dynamo_value(item) if item else None

    def create_user(self, name: str, email: str, password_hash: str) -> dict:
        user = {
            "email": email.lower(),
            "name": name,
            "password_hash": password_hash,
            "created_at": _utc_now(),
        }
        self.users_table.put_item(
            Item=user,
            ConditionExpression="attribute_not_exists(email)",
        )
        return user

    def create_booking(self, booking: dict) -> dict:
        booking = dict(booking)
        booking["user_email"] = booking["user_email"].lower()
        booking["booking_id"] = booking.get("booking_id") or f"TG-{uuid.uuid4().hex[:8].upper()}"
        booking["created_at"] = booking.get("created_at") or _utc_now()
        self.bookings_table.put_item(Item=_to_dynamo_value(booking))
        return booking

    def get_bookings_for_user(self, email: str) -> list[dict]:
        resp = self.bookings_table.query(
            KeyConditionExpression=Key("user_email").eq(email.lower())
        )
        items = [_from_dynamo_value(i) for i in resp.get("Items", [])]
        items.sort(key=lambda b: b.get("created_at", ""), reverse=True)
        return items

    def get_booking(self, email: str, booking_id: str):
        resp = self.bookings_table.get_item(
            Key={"user_email": email.lower(), "booking_id": booking_id}
        )
        item = resp.get("Item")
        return _from_dynamo_value(item) if item else None

    def cancel_booking(self, email: str, booking_id: str):
        resp = self.bookings_table.update_item(
            Key={"user_email": email.lower(), "booking_id": booking_id},
            UpdateExpression="SET #s = :status, cancelled_at = :ts",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={":status": "Cancelled", ":ts": _utc_now()},
            ReturnValues="ALL_NEW",
        )
        attrs = resp.get("Attributes")
        return _from_dynamo_value(attrs) if attrs else None

    def get_booked_seats(self, item_id: str, travel_date: str) -> set[str]:
        seats = set()
        resp = self.bookings_table.scan(
            FilterExpression=(
                Attr("service_type").eq("bus")
                & Attr("item_id").eq(item_id)
                & Attr("travel_date").eq(travel_date)
                & Attr("status").eq("Confirmed")
            ),
            ProjectionExpression="seats",
        )
        for item in resp.get("Items", []):
            seats.update(item.get("seats", []))
        return seats


_store_instance = None


def get_store():
    global _store_instance
    if _store_instance is None:
        _store_instance = DynamoDBStore() if Config.USE_AWS else LocalStore()
    return _store_instance
