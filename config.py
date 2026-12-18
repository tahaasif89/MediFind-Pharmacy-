"""App settings - all values in one place (student style)."""
import os
import secrets

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

APP_NAME = "Dawa Finder"
APP_TAGLINE = "Find your medicine nearby - at a fair price"
VERSION = "1.0.0"

# Database (SQLite file at project root)
DB_URL = "sqlite:///" + os.path.join(BASE_DIR, "dawa.db")

# JWT security
SECRET_KEY = os.environ.get("DAWA_SECRET_KEY", secrets.token_hex(32))
TOKEN_HOURS = 12
COOKIE_NAME = "dawa_token"

# AI settings: a price above this % extra (vs expected) is flagged as overcharge
OVERCHARGE_PERCENT = 15.0
# Stock-out forecast risk levels (days left)
CRITICAL_DAYS = 7
WARNING_DAYS = 14

# Search cache lifetime (seconds) - small performance feature
CACHE_SECONDS = 60
