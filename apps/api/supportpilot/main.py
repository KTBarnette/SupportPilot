import os
from pathlib import Path

import psycopg
from fastapi import FastAPI, Response
from fastapi.staticfiles import StaticFiles

from .conversation import router as conversation_router
from .voice import router as voice_router

app = FastAPI(title="SupportPilot", docs_url=None, redoc_url=None, openapi_url=None)
app.include_router(conversation_router)
app.include_router(voice_router)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/ready")
def readiness(response: Response) -> dict[str, str]:
    database_url = os.getenv("DATABASE_URL")
    if database_url:
        try:
            with psycopg.connect(
                database_url, connect_timeout=2, options="-c statement_timeout=2000"
            ) as connection:
                if connection.execute(
                    """
                    SELECT 1 FROM pg_extension WHERE extname = 'vector'
                    AND to_regclass('support_sessions') IS NOT NULL
                    AND to_regclass('support_policy_seeds') IS NOT NULL
                    """
                ).fetchone():
                    return {"status": "ready"}
        except (psycopg.Error, ValueError):
            pass

    response.status_code = 503
    return {"status": "unavailable"}


static_dir = Path(os.getenv("SUPPORTPILOT_STATIC_DIR", "static"))
if (static_dir / "index.html").is_file():
    app.mount("/", StaticFiles(directory=static_dir, html=True), name="web")
