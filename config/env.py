"""Environment helpers. Reads a local .env file (if present) and parses typed values."""
from pathlib import Path
from urllib.parse import unquote, urlparse
import os

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def env(key, default=None):
    return os.environ.get(key, default)


def env_bool(key, default=False):
    value = os.environ.get(key)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def env_int(key, default=0):
    value = os.environ.get(key)
    return int(value) if value not in (None, "") else default


def env_list(key, default=""):
    raw = os.environ.get(key, default)
    return [item.strip() for item in raw.split(",") if item.strip()]


def parse_database_url(url):
    """Convert a DATABASE_URL into a Django DATABASES entry.

    Supported: sqlite:///relative/path.sqlite3, sqlite:////absolute/path.sqlite3,
    postgres://user:pass@host:5432/name (also postgresql://).
    """
    parsed = urlparse(url)
    scheme = parsed.scheme.lower()
    if scheme == "sqlite":
        # sqlite:///rel.sqlite3 -> "rel.sqlite3"; sqlite:////abs/x.sqlite3 -> "/abs/x.sqlite3"
        path = parsed.path[1:]
        if not path:
            raise ValueError("sqlite DATABASE_URL needs a file path")
        db_path = Path(path)
        if path.startswith("/"):
            return {"ENGINE": "django.db.backends.sqlite3", "NAME": path}
        if not db_path.is_absolute():
            db_path = BASE_DIR / db_path
        return {"ENGINE": "django.db.backends.sqlite3", "NAME": str(db_path)}
    if scheme in {"postgres", "postgresql", "pgsql"}:
        return {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": unquote(parsed.path.lstrip("/")),
            "USER": unquote(parsed.username or ""),
            "PASSWORD": unquote(parsed.password or ""),
            "HOST": parsed.hostname or "",
            "PORT": str(parsed.port or ""),
            "CONN_MAX_AGE": env_int("DB_CONN_MAX_AGE", 60),
            "CONN_HEALTH_CHECKS": True,
        }
    raise ValueError(f"Unsupported DATABASE_URL scheme: {scheme}")
