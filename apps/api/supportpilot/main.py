import os
from contextlib import asynccontextmanager
from pathlib import Path
from threading import BoundedSemaphore

import psycopg
from fastapi import FastAPI, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from . import access_jwt, config
from .conversation import router as conversation_router
from .observability import router as observability_router
from .release import migration_files, migration_status
from .request_limits import LimitAPIRequests
from .tools.routes import router as tools_router
from .voice import router as voice_router


@asynccontextmanager
async def lifespan(_app):
    if config.production():
        config.release_config()
    elif (
        os.getenv("RAILWAY_ENVIRONMENT")
        or os.getenv("SUPPORTPILOT_ENV", "local") != "local"
    ):
        raise config.ConfigurationError(
            "Production configuration is required on Railway."
        )
    yield


app = FastAPI(
    title="SupportPilot",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
    lifespan=lifespan,
)
app.include_router(conversation_router)
app.include_router(voice_router)
app.include_router(tools_router)
app.include_router(observability_router)
app.add_middleware(LimitAPIRequests)


@app.exception_handler(RequestValidationError)
async def invalid_request(_request, _error):
    return JSONResponse({"detail": "Invalid request."}, status_code=422)


@app.middleware("http")
async def access_and_security_headers(request, call_next):
    if request.url.path not in access_jwt.EXEMPT and not await access_jwt.authorized(
        request.headers
    ):
        return JSONResponse(
            {"detail": "Access required."},
            status_code=401,
            headers={"Cache-Control": "no-store"},
        )
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Frame-Options"] = "DENY"
    if config.production():
        response.headers["Strict-Transport-Security"] = "max-age=86400"
        response.headers["Permissions-Policy"] = (
            "microphone=(self), camera=(), geolocation=()"
        )
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


READINESS_SLOTS = BoundedSemaphore(4)


@app.get("/api/ready")
def readiness(response: Response) -> dict[str, str]:
    if not config.production():
        return check_database(response)
    if not READINESS_SLOTS.acquire(blocking=False):
        response.status_code = 503
        return {"status": "unavailable"}
    try:
        return check_database(response)
    finally:
        READINESS_SLOTS.release()


def check_database(response: Response) -> dict[str, str]:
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
                    if config.production():
                        expected = migration_files()
                        if len(migration_status(connection, expected)) != len(expected):
                            response.status_code = 503
                            return {"status": "unavailable"}
                        mode = os.getenv("SUPPORTPILOT_RAG_MODE")
                        if mode:
                            from .rag.embeddings import model_name

                            catalog = connection.execute(
                                """SELECT 1 FROM support_policy_catalog c
                                   JOIN support_policy_seeds s USING(manifest_hash)
                                   WHERE c.singleton AND s.model=%s""",
                                (model_name(mode),),
                            ).fetchone()
                            if not catalog:
                                response.status_code = 503
                                return {"status": "unavailable"}
                    return {"status": "ready"}
        except (psycopg.Error, ValueError):
            pass

    response.status_code = 503
    return {"status": "unavailable"}


static_dir = Path(os.getenv("SUPPORTPILOT_STATIC_DIR", "static"))
if (static_dir / "index.html").is_file():
    app.mount("/", StaticFiles(directory=static_dir, html=True), name="web")
