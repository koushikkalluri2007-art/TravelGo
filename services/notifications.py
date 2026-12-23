"""Real-time booking and cancellation notification service (Amazon SNS / Local log)."""

from datetime import datetime, timezone
import json
import threading
import uuid
import boto3
from botocore.exceptions import BotoCoreError, ClientError
from config import Config

_log_lock = threading.Lock()


def _format_booking_message(booking: dict, action: str) -> tuple[str, str]:
    service_label = booking["service_type"].capitalize()
    booking_id = booking["booking_id"]

    if action == "confirmed":
        subject = f"TravelGo Booking Confirmed — {service_label} ({booking_id})"
        header = "Your TravelGo booking is confirmed!"
    else:
        subject = f"TravelGo Booking Cancelled — {service_label} ({booking_id})"
        header = "Your TravelGo booking has been cancelled."

    lines = [
        header,
        "",
        f"Booking ID: {booking_id}",
        f"Status: {booking['status']}",
        f"Traveller: {booking.get('passenger_name', '')} ({booking['user_email']})",
        f"Service: {service_label} — {booking['title']}",
        f"Details: {booking['subtitle']}",
        f"Travel Date: {booking['travel_date']}",
    ]
    if booking.get("seats"):
        lines.append(f"Selected Seats: {', '.join(booking['seats'])}")
    if booking.get("nights"):
        lines.append(f"Nights: {booking['nights']}")
    lines.append(f"Guests / Passengers: {booking.get('passengers', 1)}")
    lines.append(f"Total Amount: {Config.CURRENCY_SYMBOL}{booking['amount']:,.0f}")
    lines.append("")
    lines.append("Thank you for travelling with TravelGo.")

    return subject, "\n".join(lines)


def _append_local_log(entry: dict):
    Config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    with _log_lock:
        logs = []
        if Config.SNS_LOG_PATH.exists():
            try:
                logs = json.loads(Config.SNS_LOG_PATH.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                logs = []
        logs.insert(0, entry)
        logs = logs[:50]  # keep latest 50 alerts
        Config.SNS_LOG_PATH.write_text(json.dumps(logs, indent=2), encoding="utf-8")


def send_booking_alert(booking: dict, action: str = "confirmed") -> dict:
    """Publish a booking/cancellation alert via Amazon SNS (or log locally in demo mode)."""
    subject, message = _format_booking_message(booking, action)
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    if Config.USE_AWS and Config.SNS_TOPIC_ARN:
        try:
            sns = boto3.client("sns", region_name=Config.AWS_REGION)
            response = sns.publish(
                TopicArn=Config.SNS_TOPIC_ARN,
                Subject=subject[:100],
                Message=message,
            )
            return {
                "channel": "Amazon SNS",
                "sent": True,
                "message_id": response.get("MessageId", ""),
                "timestamp": timestamp,
            }
        except (BotoCoreError, ClientError) as exc:
            return {
                "channel": "Amazon SNS",
                "sent": False,
                "error": str(exc),
                "timestamp": timestamp,
            }

    # Local simulation (useful for testing without AWS credentials)
    alert_id = f"sns-local-{uuid.uuid4().hex[:8]}"
    _append_local_log(
        {
            "alert_id": alert_id,
            "user_email": booking["user_email"],
            "booking_id": booking["booking_id"],
            "action": action,
            "subject": subject,
            "message": message,
            "timestamp": timestamp,
        }
    )
    return {
        "channel": "Local SNS Simulator",
        "sent": True,
        "message_id": alert_id,
        "timestamp": timestamp,
    }


def get_local_alerts(user_email: str) -> list[dict]:
    if Config.USE_AWS or not Config.SNS_LOG_PATH.exists():
        return []
    with _log_lock:
        try:
            logs = json.loads(Config.SNS_LOG_PATH.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return []
    return [log for log in logs if log.get("user_email") == user_email]


# Customer SES integration
_original_send_booking_alert = send_booking_alert

def send_booking_alert(booking, action="confirmed"):
    result = _original_send_booking_alert(booking, action)

    if Config.USE_AWS:
        try:
            subject, message = _format_booking_message(booking, action)

            ses = boto3.client(
                "ses",
                region_name=Config.AWS_REGION
            )

            response = ses.send_email(
                Source="nandhu.kalluri.2007@gmail.com",
                Destination={
                    "ToAddresses": [booking["user_email"]]
                },
                Message={
                    "Subject": {
                        "Data": subject,
                        "Charset": "UTF-8"
                    },
                    "Body": {
                        "Text": {
                            "Data": message,
                            "Charset": "UTF-8"
                        }
                    }
                }
            )

            result["customer_email_sent"] = True
            print("Customer SES email accepted", flush=True)

        except Exception as exc:
            result["customer_email_sent"] = False
            print("Customer SES error:", exc, flush=True)

    return result
