import os

from dotenv import load_dotenv

load_dotenv()


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-secret-change-me")
    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL", "mysql+pymysql://masarak:masarak@127.0.0.1:3306/masarak?charset=utf8mb4"
    )
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True, "pool_recycle": 280}
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"

    SCRAPER_USER_AGENT = os.getenv("SCRAPER_USER_AGENT", "MasarakBot/1.0 (Al Yamamah University GP2 student project)")
    SCRAPER_DELAY_SECONDS = float(os.getenv("SCRAPER_DELAY_SECONDS", "3"))
    SCRAPER_TIMEOUT_SECONDS = float(os.getenv("SCRAPER_TIMEOUT_SECONDS", "12"))
    SCRAPER_CACHE_MINUTES = int(os.getenv("SCRAPER_CACHE_MINUTES", "10"))
    SCRAPER_SCHEDULE_ENABLED = os.getenv("SCRAPER_SCHEDULE_ENABLED", "0") == "1"
    SCRAPER_SCHEDULE_HOUR = int(os.getenv("SCRAPER_SCHEDULE_HOUR", "3"))

    # payment / SMS sandboxes
    SANDBOX_SMS_CODE = "123456"
    SANDBOX_BANK_OTP = "1234"
