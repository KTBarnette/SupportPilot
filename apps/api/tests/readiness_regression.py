"""Check reused-volume readiness against disposable PostgreSQL schemas."""

import os
from pathlib import Path
from uuid import uuid4

import psycopg
from fastapi import Response

from supportpilot.main import health, readiness

MIGRATIONS = Path("/migrations")


def run():
    original = os.environ["DATABASE_URL"]
    schema = f"readiness_{uuid4().hex}"
    with psycopg.connect(original, autocommit=True) as db:
        db.execute(f"CREATE SCHEMA {schema}")
        try:
            db.execute(f"SET search_path TO {schema}, public")
            # Readiness supplies its own libpq options, so override connection targeting.
            from unittest.mock import patch

            connect = psycopg.connect

            def isolated(url, **kwargs):
                kwargs["options"] += f" -c search_path={schema},public"
                return connect(original, **kwargs)

            with patch("supportpilot.main.psycopg.connect", isolated):
                for filename in sorted(MIGRATIONS.glob("*.sql")):
                    if filename.name.startswith("001"):
                        continue  # vector is already present in the disposable cluster
                    db.execute(filename.read_text())
                    response = Response()
                    if filename.name.startswith(("002", "003", "004")):
                        assert readiness(response) == {"status": "unavailable"}
                        assert response.status_code == 503
                        assert health() == {"status": "ok"}
                    elif filename.name.startswith("005"):
                        assert readiness(response) == {"status": "ready"}
                    if filename.name.startswith("002"):
                        db.execute("UPDATE m1_voice_budget SET reservations=1")
                    assert db.execute(
                        "SELECT reservations FROM m1_voice_budget"
                    ).fetchone() == (1,)
        finally:
            db.execute(f"DROP SCHEMA {schema} CASCADE")


if __name__ == "__main__":
    run()
    print("Reused database readiness and retained reservation regression passed.")
