"""Bounded, session-scoped diagnostics. Raw prompts and result data stay out."""

from datetime import timedelta

import psycopg
from fastapi import APIRouter, HTTPException, Request, Response

from . import session_store as state
from .rag.embeddings import LIVE_MODEL
from .voice_provider import ANSWER_MODEL, TRANSCRIBE_MODEL

router = APIRouter()
TOOL_NAMES = {
    "verify_identity",
    "get_subscription",
    "get_contract",
    "retrieve_policy",
    "prepare_upgrade",
}
TRACE_TYPES = (
    "started",
    "prompt_profile",
    "planner_started",
    "planner_choice",
    "planner_failed",
    "agent_duration",
    "provider_usage",
    "voice_metric",
    "retrieval_started",
    "evidence_checked",
    "tool_started",
    "tool_retrying",
    "tool_result",
    "tool_failed",
    "confirmation_required",
    "action_recorded",
    "completed",
    "failed",
    "cancelled",
)
RETRYABLE = {"rate_limit", "upstream", "timeout", "transport", "stream_interrupted"}


def recovery(error):
    retry = error.retry_after if type(error.retry_after) is int else None
    retry = (
        max(0, retry)
        if retry is not None
        else (2 if error.reason == "rate_limit" else 0)
    )
    message = str(error)
    if error.retry_after:
        message += f" Wait at least {error.retry_after} seconds before trying again."
    elif error.reason in {"rate_limit", "upstream"}:
        message += " Wait briefly before trying again."
    return message, {
        "reason": error.reason,
        "retryable": error.reason in RETRYABLE and retry <= 120,
        "retry_seconds": retry,
    }


def token_count(value):
    return value if type(value) is int and 0 <= value <= 1_000_000 else None


# Standard uncached input and output, in nano-dollars per token.
TEXT_RATES = {ANSWER_MODEL: (100, 500), "gpt-5-nano": (50, 400)}


USAGE_MODELS = {
    "planner": {ANSWER_MODEL},
    "transcription": {TRANSCRIBE_MODEL},
    "embedding": {LIVE_MODEL},
}


def usage_fields(counts, *, model=ANSWER_MODEL, source=None):
    if model not in (TEXT_RATES if source is None else USAGE_MODELS.get(source, ())):
        return None
    result = {"model": model}
    if source is not None:
        result["usage_source"] = source

    input_count = token_count(counts.get("input_tokens"))
    output_count = token_count(counts.get("output_tokens"))
    if input_count is not None:
        result["input_tokens"] = input_count
    if output_count is not None and source != "embedding":
        result["output_tokens"] = output_count
    if "input_tokens" in result or "output_tokens" in result:
        result["tokens_kind"] = "provider_reported"

    nanos = None
    if model in TEXT_RATES and input_count is not None and output_count is not None:
        # Use the uncached input rate for a reproducible estimate.
        input_rate, output_rate = TEXT_RATES[model]
        nanos = input_count * input_rate + output_count * output_rate
    elif source == "embedding" and input_count is not None:
        nanos = input_count * 20  # $0.02 per million input tokens.
    elif source == "transcription":
        seconds = counts.get("audio_seconds")
        if type(seconds) in (int, float) and 0 <= seconds <= 75:
            result["audio_seconds"] = seconds
            nanos = round(seconds * 17_000_000 / 60)  # $0.017 per minute.

    if nanos is not None:
        result.update(
            estimated_usd=f"{nanos // 1_000_000_000}.{nanos % 1_000_000_000:09d}",
            cost_kind="estimate",
        )
    if "tokens_kind" not in result and "audio_seconds" not in result:
        if source is None:
            return None
        result["usage_status"] = "unavailable"
    return result


async def note(token, turn_id, kind, payload):
    try:
        await state.store.progress(token, turn_id, kind, payload)
    except psycopg.Error:
        # Observability must not make a reply or an action fail.
        pass


def public_step(row, origin):
    kind = row["type"]
    raw = row["payload"] if isinstance(row["payload"], dict) else {}
    step = {
        "type": kind,
        "elapsed_ms": max(
            0, round((row["created_at"] - origin) / timedelta(milliseconds=1))
        ),
    }
    if kind == "prompt_profile":
        step["profile"] = (
            raw.get("profile")
            if raw.get("profile") in ("canonical_support_v1", "grounded_support_v1")
            else "unavailable"
        )
        step["context_messages"] = min(6, token_count(raw.get("context_messages")) or 0)
    elif kind == "provider_usage":
        model = raw.get("model")
        source = raw.get("usage_source")
        usage = (
            usage_fields(raw, model=model, source=source)
            if isinstance(model, str) and (source is None or isinstance(source, str))
            else None
        )
        if usage:
            step.update(usage)
    elif kind in {"agent_duration", "voice_metric"}:
        elapsed = token_count(raw.get("elapsed_ms"))
        stage = raw.get("stage", "agent")
        if elapsed is not None and stage in (
            "agent",
            "transcription",
            "synthesis",
            "render_stop",
        ):
            step.update(
                stage=stage,
                duration_ms=elapsed,
                metric_kind="measured",
                source="browser_reported_audio_clock"
                if stage == "render_stop"
                else "server_monotonic",
            )
    elif (
        (kind.startswith("tool_") or kind == "planner_choice")
        and isinstance(raw.get("tool"), str)
        and raw["tool"] in TOOL_NAMES
    ):
        step["tool"] = raw["tool"]
        if type(raw.get("attempt")) is int and raw["attempt"] in (1, 2):
            step["attempt"] = raw["attempt"]
    elif kind == "planner_failed":
        if raw.get("reason") in (
            "planner_invalid",
            "planner_unavailable",
            "planner_timeout",
            "planner_stopped",
        ):
            step["reason"] = raw["reason"]
    elif kind == "failed":
        reason = raw.get("reason")
        if isinstance(reason, str) and reason in RETRYABLE | {
            "quota",
            "access",
            "output_limit",
            "stream_incomplete",
            "rejected",
            "incomplete",
        }:
            step["reason"] = reason
    return step


@router.get("/api/observability")
async def view(request: Request, response: Response):
    from .conversation import authenticated

    token = authenticated(request, read=True)
    response.headers["Cache-Control"] = "no-store"
    try:
        async with state.connect() as db:
            if not await state.one(
                db,
                "SELECT 1 FROM support_sessions WHERE id=%s AND expires_at > now()",
                (token,),
            ):
                raise HTTPException(401, "Your session expired.")
            events = await state.rows(
                db,
                """
                WITH recent AS (
                    SELECT turn_id,created_at FROM support_events WHERE session_id=%s AND type='started'
                    ORDER BY sequence DESC LIMIT 8
                )
                SELECT e.turn_id,e.modality,e.type,e.payload,e.created_at,r.created_at AS turn_start
                FROM support_events e JOIN recent r USING(turn_id)
                WHERE e.session_id=%s AND e.type=ANY(%s)
                ORDER BY r.created_at DESC,e.sequence
                """,
                (token, token, list(TRACE_TYPES)),
            )
    except psycopg.Error as exc:
        raise HTTPException(503, "Diagnostics are temporarily unavailable.") from exc
    turns = {}
    for row in events:
        turn_id = str(row["turn_id"])
        turn = turns.setdefault(
            turn_id, {"turn_id": turn_id, "modality": row["modality"], "steps": []}
        )
        turn["steps"].append(public_step(row, row["turn_start"]))
    return {
        "turns": list(turns.values()),
        "retention": "last_eight_turns_within_journal",
    }
