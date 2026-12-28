"""Validate deployment configuration before touching the database."""
import os
from urllib.parse import urlsplit

def validate_settings(database_url, demo, env=None):
    env = os.environ if env is None else env
    mode = env.get("MEDISHIFT_ENV", "local")
    if mode not in {"local", "production"}:
        raise RuntimeError("MEDISHIFT_ENV must be local or production.")
    if not database_url.startswith(("sqlite:///", "postgresql://", "postgres://")):
        raise RuntimeError("DATABASE_URL must be a SQLite or PostgreSQL URI.")
    if env.get("MEDISHIFT_DEMO", "1" if demo else "0") not in {"0", "1"}:
        raise RuntimeError("MEDISHIFT_DEMO must be 0 or 1.")
    if env.get("COOKIE_SECURE", "1" if database_url.startswith(("postgresql://","postgres://")) else "0") not in {"0", "1"}:
        raise RuntimeError("COOKIE_SECURE must be 0 or 1.")
    if mode == "production":
        if demo or not database_url.startswith(("postgresql://", "postgres://")):
            raise RuntimeError("Production requires PostgreSQL and MEDISHIFT_DEMO=0.")
        if env.get("COOKIE_SECURE") != "1":
            raise RuntimeError("Production requires COOKIE_SECURE=1.")
        origin = env.get("PUBLIC_ORIGIN", "")
        try:
            parsed = urlsplit(origin)
            valid = (parsed.scheme == "https" and bool(parsed.hostname)
                     and not parsed.username and not parsed.password and
                     parsed.path in ("", "/") and not parsed.query and not parsed.fragment)
            _ = parsed.port  # reject malformed ports
        except ValueError:
            valid = False
        if not valid:
            raise RuntimeError("Production requires an exact HTTPS PUBLIC_ORIGIN.")

def production():
    return os.getenv("MEDISHIFT_ENV") == "production"
