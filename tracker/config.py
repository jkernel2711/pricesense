import os
from pathlib import Path

try:
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
except ImportError:  # python-dotenv is optional
    pass

ROOT = Path(__file__).resolve().parent.parent

DB_PATH = Path(os.getenv("TRACKER_DB", ROOT / "data" / "tracker.db"))
if not DB_PATH.is_absolute():
    DB_PATH = ROOT / DB_PATH

# TRACKER_MODEL is the previous name of this setting.
MODEL = os.getenv("LLM_MODEL") or os.getenv("TRACKER_MODEL", "")
EFFORT = os.getenv("TRACKER_EFFORT", "low")
SCRAPE_INTERVAL_MIN = float(os.getenv("TRACKER_SCRAPE_INTERVAL_MIN", "360"))
HOST_DELAY_SEC = float(os.getenv("TRACKER_HOST_DELAY_SEC", "2.0"))
USER_AGENT = os.getenv(
    "TRACKER_USER_AGENT", "PriceSentimentTracker/1.0 (+https://example.com/contact)"
)
FORECAST_HORIZON_DAYS = int(os.getenv("TRACKER_FORECAST_DAYS", "14"))
