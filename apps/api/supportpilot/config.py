import os
import re
from dataclasses import dataclass, field
from urllib.parse import urlsplit

import psycopg
from psycopg.conninfo import conninfo_to_dict

LOCAL_MODE = "local"
PRODUCTION = "production"
MAX_BUDGET_MILLS = 900


class ConfigurationError(ValueError):
    pass


@dataclass(frozen=True)
class ReleaseConfig:
    origin: str
    host: str
    port: int
    database_url: str = field(repr=False)
    reviewer_code: str = field(repr=False)


def production():
    return os.getenv("SUPPORTPILOT_ENV", LOCAL_MODE) == PRODUCTION


def budget_mills():
    raw = os.getenv(
        "SUPPORTPILOT_RESERVATION_LIMIT_MILLS", "0" if production() else "900"
    )
    return (
        int(raw)
        if re.fullmatch(r"[0-9]{1,3}", raw) and int(raw) <= MAX_BUDGET_MILLS
        else 0
    )


def paid_enabled():
    return not production() or (
        os.getenv("SUPPORTPILOT_ALLOW_PAID") == "1" and budget_mills() > 0
    )


def release_config():
    if not production():
        raise ConfigurationError(
            "Set SUPPORTPILOT_ENV=production for the release entrypoint."
        )
    origin = os.getenv("SUPPORTPILOT_ORIGIN", "")
    authority = re.fullmatch(
        r"https://([a-z0-9][a-z0-9.\-]*)(?::([0-9]{1,5}))?", origin
    )
    if not authority or (authority[2] and not 1 <= int(authority[2]) <= 65535):
        raise ConfigurationError(
            "SUPPORTPILOT_ORIGIN must be one canonical HTTPS origin."
        )
    database_url = os.getenv("DATABASE_URL", "")
    try:
        parsed = urlsplit(database_url)
        connection = conninfo_to_dict(database_url)
        database_host = connection.get("host", "")
        private = re.fullmatch(r"[a-z0-9-]+\.railway\.internal", database_host)
        if (
            parsed.scheme not in ("postgresql", "postgres")
            or not private
            or connection.get("hostaddr")
            or not connection.get("password")
            or not connection.get("user")
            or not connection.get("dbname")
        ):
            raise ValueError
    except (ValueError, TypeError, psycopg.Error):
        raise ConfigurationError(
            "DATABASE_URL must use password authentication and private Railway DNS."
        ) from None
    reviewer_code = os.getenv("SUPPORTPILOT_REVIEWER_CODE", "")
    if not re.fullmatch(r"[a-zA-Z0-9_-]{32,128}", reviewer_code):
        raise ConfigurationError(
            "SUPPORTPILOT_REVIEWER_CODE requires 32–128 URL-safe characters."
        )
    try:
        port = int(os.getenv("PORT", "8080"))
        if not 1 <= port <= 65535:
            raise ValueError
    except ValueError:
        raise ConfigurationError("PORT must be between 1 and 65535.") from None
    configured = os.getenv("SUPPORTPILOT_RESERVATION_LIMIT_MILLS", "0")
    if (
        not re.fullmatch(r"[0-9]{1,3}", configured)
        or int(configured) > MAX_BUDGET_MILLS
    ):
        raise ConfigurationError("Reservation ceiling must be 0–900 milli-dollars.")
    for flag in (
        "SUPPORTPILOT_ALLOW_PAID",
        "SUPPORTPILOT_LIVE_CHAT",
        "SUPPORTPILOT_LIVE_VOICE",
    ):
        if os.getenv(flag, "0") not in {"0", "1"}:
            raise ConfigurationError(f"{flag} must be 0 or 1.")
    rag = os.getenv("SUPPORTPILOT_RAG_MODE", "")
    tools = os.getenv("SUPPORTPILOT_TOOLS", "")
    if (
        rag not in {"", "offline", "live"}
        or tools not in {"", "offline", "provider"}
        or (tools and rag != "offline")
    ):
        raise ConfigurationError(
            "Set a supported RAG mode and use tools with offline RAG."
        )
    live = (
        tools == "provider"
        or rag == "live"
        or any(
            os.getenv(flag) == "1"
            for flag in (
                "SUPPORTPILOT_LIVE_CHAT",
                "SUPPORTPILOT_LIVE_VOICE",
            )
        )
    )
    if live and (not paid_enabled() or not os.getenv("OPENAI_API_KEY", "").strip()):
        raise ConfigurationError(
            "Live provider features require explicit paid opt-in, a positive cap and a runtime key."
        )
    from .access_jwt import require_access_config

    require_access_config()
    host = origin.removeprefix("https://")
    return ReleaseConfig(origin, host, port, database_url, reviewer_code)
