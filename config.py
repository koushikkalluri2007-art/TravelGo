import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


class Config:
    SECRET_KEY = os.environ["FLASK_SECRET_KEY"]
    # Toggle between real AWS (DynamoDB + SNS) and local JSON demo mode
    USE_AWS = os.environ.get("USE_AWS", "false").lower() in ("true", "1", "yes")

    # AWS settings (used when USE_AWS=true; credentials come from the EC2 IAM Role)
    AWS_REGION = os.environ.get("AWS_REGION", "us-east-1")
    USERS_TABLE = os.environ.get("USERS_TABLE", "Users")
    BOOKINGS_TABLE = os.environ.get("BOOKINGS_TABLE", "Bookings")
    SNS_TOPIC_ARN = os.environ.get("SNS_TOPIC_ARN", "")

    # Local fallback storage paths (used when USE_AWS=false)
    DATA_DIR = BASE_DIR / "data"
    LOCAL_STORE_PATH = DATA_DIR / "local_store.json"
    SNS_LOG_PATH = DATA_DIR / "sns_alerts.json"

    # App settings
    MAX_SEATS_PER_BOOKING = 6
    CURRENCY_SYMBOL = "₹"
