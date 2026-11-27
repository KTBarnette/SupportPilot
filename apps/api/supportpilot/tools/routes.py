import json
import re
from uuid import UUID

import psycopg
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse

from . import executor, store

router = APIRouter()


def unique_fields(pairs):
    result = dict(pairs)
    if len(pairs) != len(result):
        raise ValueError("Duplicate JSON field")
    return result


async def body(request):
    from ..conversation import authenticated

    token = authenticated(request)
    if not executor.enabled():
        raise HTTPException(404, "Synthetic tools are disabled.")
    if (
        request.headers.get("content-type", "").split(";")[0].strip()
        != "application/json"
    ):
        raise HTTPException(415, "Send application/json.")
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > 512:
            raise HTTPException(413, "Request too large.")
        data.extend(chunk)
    try:
        value = json.loads(data, object_pairs_hook=unique_fields)
    except (ValueError, UnicodeError):
        value = None
    if not isinstance(value, dict):
        raise HTTPException(422, "Request format is invalid.")
    return token, value


@router.post("/api/identity/verify")
async def verify(request: Request):
    token, value = await body(request)
    alias, code = value.get("account_alias"), value.get("demo_code")
    if (
        set(value) != {"account_alias", "demo_code"}
        or not isinstance(alias, str)
        or not isinstance(code, str)
        or not re.fullmatch(r"[a-z0-9-]{1,40}", alias)
        or not 1 <= len(code) <= 24
    ):
        raise HTTPException(422, "Verification format is invalid.")
    try:
        status = await store.verify(token, alias, code)
    except psycopg.Error:
        raise HTTPException(503, "Verification is temporarily unavailable.") from None
    codes = {
        "verified": 200,
        "verification_failed": 403,
        "expired": 401,
        "rate_limited": 429,
    }
    return JSONResponse(
        {"status": status},
        status_code=codes[status],
        headers={"Cache-Control": "no-store"},
    )


@router.post("/api/confirmations/{confirmation_id}/{operation}")
async def decide(confirmation_id: UUID, operation: str, request: Request):
    token, value = await body(request)
    if operation not in {"accept", "cancel"} or value != {"decision": operation}:
        raise HTTPException(422, "Choose an explicit confirmation action.")
    try:
        status, receipt = await store.decide(
            token, confirmation_id, accept=operation == "accept"
        )
    except psycopg.Error:
        status, receipt = "confirmation_unavailable", None
    if status == "recorded":
        return JSONResponse({"receipt": receipt}, headers={"Cache-Control": "no-store"})
    if status == "cancelled":
        return JSONResponse(
            {"status": "cancelled"}, headers={"Cache-Control": "no-store"}
        )
    code = {"confirmation_not_found": 404, "confirmation_unavailable": 503}.get(
        status, 409
    )
    return JSONResponse(
        {"error": status}, status_code=code, headers={"Cache-Control": "no-store"}
    )
