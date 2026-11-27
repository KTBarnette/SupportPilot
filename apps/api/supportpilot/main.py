import os
from pathlib import Path

import psycopg
from fastapi import FastAPI, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from .conversation import router as conversation_router
from .observability import router as observability_router
from .request_limits import LimitAPIRequests
from .tools.routes import router as tools_router
from .voice import router as voice_router

app = FastAPI(title="SupportPilot", docs_url=None, redoc_url=None, openapi_url=None)
app.include_router(conversation_router)
app.include_router(voice_router)
app.include_router(tools_router)
app.include_router(observability_router)
app.add_middleware(LimitAPIRequests)


@app.exception_handler(RequestValidationError)
async def invalid_request(_request, _error):
    return JSONResponse({"detail": "Invalid request."}, status_code=422)


@app.middleware("http")
async def security_headers(request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Frame-Options"] = "DENY"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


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
                    AND NOT EXISTS (
                        SELECT 1 FROM unnest(ARRAY[
                            'm1_voice_budget', 'support_sessions', 'support_turns',
                            'support_messages', 'support_events', 'support_policy_seeds',
                            'support_policy_catalog', 'support_policy_bindings',
                            'support_policy_accounts', 'support_policy_revisions',
                            'support_policy_chunks',
                            'support_policy_embeddings', 'support_policy_facts',
                            'support_fixture_identities', 'support_upgrade_quotes',
                            'support_upgrade_receipts'
                        ]) AS required(name) WHERE to_regclass(format('%I.%I', current_schema(), required.name)) IS NULL
                    )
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
