"""Initialize and launch the same container in local or release mode."""

import argparse
import asyncio
import hashlib
import os
import sys
from pathlib import Path

import psycopg

from .config import ConfigurationError, production, release_config

MIGRATIONS = Path(__file__).resolve().parents[1] / "migrations"
POLICIES = Path(__file__).resolve().parents[1] / "fixtures/m3"


def migration_files():
    files = sorted(MIGRATIONS.glob("[0-9][0-9][0-9]_*.sql"))
    if not files:
        raise ConfigurationError("No packaged migrations are available.")
    return {
        file.name: (file, hashlib.sha256(file.read_bytes()).hexdigest())
        for file in files
    }


def migration_status(db, expected=None):
    expected = migration_files() if expected is None else expected
    recorded = dict(
        db.execute("SELECT name, sha256 FROM support_schema_migrations").fetchall()
    )
    for name, digest in recorded.items():
        if name not in expected or expected[name][1] != digest:
            raise ConfigurationError(
                "The schema migration history does not match this image."
            )
    return recorded


def migrate(url):
    expected = migration_files()
    with psycopg.connect(
        url,
        connect_timeout=5,
        options="-c statement_timeout=30000 -c lock_timeout=10000",
    ) as db:
        db.execute("SELECT pg_advisory_xact_lock(876504)")
        db.execute("""
            CREATE TABLE IF NOT EXISTS support_schema_migrations (
                name text PRIMARY KEY, sha256 text NOT NULL, applied_at timestamptz NOT NULL DEFAULT now()
            )
        """)
        recorded = migration_status(db, expected)
        seen_gap = False
        for name, (file, digest) in expected.items():
            if name in recorded:
                if seen_gap:
                    raise ConfigurationError("The recorded schema has a migration gap.")
                continue
            seen_gap = True
            body = file.read_text().strip()
            if body.startswith("BEGIN;") and body.endswith("COMMIT;"):
                body = body[len("BEGIN;") : -len("COMMIT;")]
            db.execute(body, prepare=False)
            db.execute(
                "INSERT INTO support_schema_migrations(name, sha256) VALUES (%s,%s)",
                (name, digest),
            )
    return len(expected) - len(recorded)


def prepare():
    settings = release_config()
    changed = migrate(settings.database_url)
    print(f"Release schema validated. Applied {changed} migration(s).", flush=True)
    if os.getenv("SUPPORTPILOT_RAG_MODE") == "offline":
        from .rag.seed import seed

        asyncio.run(seed(POLICIES))
        print("Offline policy catalog ready.", flush=True)
    return settings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command", choices=("start", "migrate"), default="start", nargs="?"
    )
    args = parser.parse_args()
    try:
        if args.command == "migrate":
            changed = migrate(release_config().database_url)
            print(
                f"Release schema validated. Applied {changed} migration(s).", flush=True
            )
            return
        port = prepare().port if production() else 8080
    except (ConfigurationError, psycopg.Error, LookupError, OSError, ValueError):
        print(
            "Release initialization failed. Check environment, network, schema and policy configuration.",
            file=sys.stderr,
        )
        raise SystemExit(1) from None
    os.execv(
        sys.executable,
        [
            sys.executable,
            "-m",
            "uvicorn",
            "supportpilot.main:app",
            "--host",
            "0.0.0.0",
            "--port",
            str(port),
            "--no-proxy-headers",
            "--ws-max-size",
            "8192",
            "--ws-max-queue",
            "8",
            "--ws-per-message-deflate",
            "false",
        ],
    )


if __name__ == "__main__":
    main()
