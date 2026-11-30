import os

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = os.path.abspath(os.path.dirname(__file__))


def env_list(name, default=""):
    return [value.strip() for value in os.getenv(name, default).split(",") if value.strip()]


class BaseConfig:
    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL", "mysql+pymysql://root:@localhost:3306/riffmatch?charset=utf8mb4"
    )
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_recycle": int(os.getenv("DB_POOL_RECYCLE", "280")),
        "pool_pre_ping": True,
        "pool_size": int(os.getenv("DB_POOL_SIZE", "10")),
        "max_overflow": int(os.getenv("DB_MAX_OVERFLOW", "20")),
    }
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    SECRET_KEY = os.getenv("SESSION_SECRET_KEY")
    SESSION_TYPE = os.getenv("SESSION_TYPE", "redis")
    SESSION_REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
    SESSION_KEY_PREFIX = "riffmatch:session:"
    SESSION_ID_LENGTH = 32
    SESSION_PERMANENT = True
    PERMANENT_SESSION_LIFETIME = int(os.getenv("SESSION_LIFETIME_SECONDS", "86400"))
    SESSION_COOKIE_NAME = "riffmatch_session"
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = False

    RATELIMIT_STORAGE_URI = os.getenv("REDIS_URL", "redis://localhost:6379/0")
    RATELIMIT_HEADERS_ENABLED = True
    RATELIMIT_ENABLED = True
    SOCKETIO_MESSAGE_QUEUE = os.getenv("SOCKETIO_MESSAGE_QUEUE") or os.getenv("REDIS_URL")
    ALLOWED_ORIGINS = env_list("ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")

    UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads")
    MAX_CONTENT_LENGTH = 5 * 1024 * 1024
    MAX_IMAGE_DIMENSION = int(os.getenv("MAX_IMAGE_DIMENSION", "2048"))
    MAX_IMAGE_SOURCE_PIXELS = int(os.getenv("MAX_IMAGE_SOURCE_PIXELS", "25000000"))
    STORAGE_BACKEND = os.getenv("STORAGE_BACKEND", "local")
    STORAGE_BUCKET = os.getenv("STORAGE_BUCKET")
    STORAGE_ENDPOINT_URL = os.getenv("STORAGE_ENDPOINT_URL")
    STORAGE_REGION = os.getenv("STORAGE_REGION", "us-east-1")
    STORAGE_PUBLIC_URL = os.getenv("STORAGE_PUBLIC_URL")
    SENTRY_DSN = os.getenv("SENTRY_DSN")
    LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
    TRUST_PROXY_HOPS = int(os.getenv("TRUST_PROXY_HOPS", "0"))
    ENVIRONMENT = "development"
    TESTING = False


class DevelopmentConfig(BaseConfig):
    pass


class ProductionConfig(BaseConfig):
    ENVIRONMENT = "production"
    SESSION_COOKIE_SECURE = True


class TestConfig(BaseConfig):
    ENVIRONMENT = "test"
    TESTING = True
    SECRET_KEY = "x" * 64
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SQLALCHEMY_ENGINE_OPTIONS = {}
    SESSION_TYPE = "cachelib"
    RATELIMIT_ENABLED = False
    SOCKETIO_MESSAGE_QUEUE = None
    ALLOWED_ORIGINS = ["http://localhost"]


CONFIGS = {
    "development": DevelopmentConfig,
    "production": ProductionConfig,
    "test": TestConfig,
}


def selected_config():
    environment = os.getenv("APP_ENV", "development").lower()
    try:
        return CONFIGS[environment]
    except KeyError as exc:
        raise RuntimeError(f"Unknown APP_ENV: {environment}.") from exc


def validate_config(app):
    if len(str(app.config.get("SECRET_KEY") or "")) < 32:
        raise RuntimeError("SESSION_SECRET_KEY must contain at least 32 characters.")
    if app.config["SESSION_TYPE"] not in {"redis", "cachelib"}:
        raise RuntimeError("SESSION_TYPE must be 'redis' or 'cachelib'.")
    if app.config["STORAGE_BACKEND"] not in {"local", "s3"}:
        raise RuntimeError("STORAGE_BACKEND must be 'local' or 's3'.")
    if app.config["TRUST_PROXY_HOPS"] < 0:
        raise RuntimeError("TRUST_PROXY_HOPS cannot be negative.")
    if app.config["ENVIRONMENT"] == "production":
        required = {
            "DATABASE_URL": os.getenv("DATABASE_URL"),
            "REDIS_URL": os.getenv("REDIS_URL"),
            "ALLOWED_ORIGINS": os.getenv("ALLOWED_ORIGINS"),
        }
        missing = [name for name, value in required.items() if not value]
        if missing:
            raise RuntimeError(f"Missing production configuration: {', '.join(missing)}")
        if "*" in app.config["ALLOWED_ORIGINS"]:
            raise RuntimeError("ALLOWED_ORIGINS cannot contain '*' in production.")
        if app.config["STORAGE_BACKEND"] == "s3" and not app.config.get("STORAGE_BUCKET"):
            raise RuntimeError("STORAGE_BUCKET is required when STORAGE_BACKEND=s3.")
