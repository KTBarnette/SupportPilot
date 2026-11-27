import asyncio
import base64
import json
import logging
import os
import re
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field, replace

import httpx
from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import WebSocketException

TRANSCRIBE_MODEL = "gpt-live-transcribe"
ANSWER_MODEL = "gpt-5-nano"
SAMPLE_RATE = 24_000
ANSWER_TOKENS = 96
MESSAGE_BYTES = 800
ANSWER_TIMEOUT = 12
logger = logging.getLogger("uvicorn.error")
QUOTA_ERRORS = {
    "insufficient_quota",
    "organization_spend_limit_exceeded",
    "project_spend_limit_exceeded",
    "organization_usage_limit_exceeded",
}
SAFE_ERROR_CODES = QUOTA_ERRORS | {
    "invalid_api_key",
    "missing_scope",
    "model_not_found",
    "rate_limit_exceeded",
    "slow_down",
    "server_error",
    "server_is_overloaded",
}
RATE_HEADERS = (
    "x-ratelimit-limit-requests",
    "x-ratelimit-remaining-requests",
    "x-ratelimit-limit-tokens",
    "x-ratelimit-remaining-tokens",
    "x-ratelimit-limit-project-tokens",
    "x-ratelimit-remaining-project-tokens",
)
SUPPORT_INSTRUCTIONS = (
    "You are SupportPilot, a customer support assistant for a fictional product. "
    "Answer directly and use recent context when relevant. Keep replies concise and "
    "clear. Say when you lack information. Do not claim access to private account "
    "details or unprovided policies, perform actions, or request personal data."
)


class VoiceProviderError(Exception):
    pass


class AnswerFailure(VoiceProviderError):
    def __init__(self, reason: str, message: str, retry_after: int | None = None):
        super().__init__(message)
        self.reason = reason
        self.retry_after = retry_after


def numeric_header(value: str | None) -> int | None:
    if value and value.isascii() and value.isdecimal() and len(value) <= 9:
        return int(value)
    return None


def response_object(response: httpx.Response) -> dict:
    try:
        body = response.json()
    except ValueError:
        return {}
    return body if isinstance(body, dict) else {}


def provider_error_code(body: dict) -> str | None:
    error = body.get("error")
    code = error.get("code") if isinstance(error, dict) else None
    return code if isinstance(code, str) and code in SAFE_ERROR_CODES else None


def classify_rejection(response: httpx.Response, code: str | None) -> AnswerFailure:
    status = response.status_code
    retry_after = numeric_header(response.headers.get("Retry-After"))
    if code in QUOTA_ERRORS:
        return AnswerFailure(
            "quota",
            "OpenAI quota or spend limit reached. Check project usage before trying again.",
        )
    if status == 429 or code in {"rate_limit_exceeded", "slow_down"}:
        return AnswerFailure(
            "rate_limit",
            "OpenAI is rate limiting answers.",
            retry_after,
        )
    if status in (401, 403, 404):
        return AnswerFailure(
            "access",
            "OpenAI denied answer access. Check the project key and model permissions.",
        )
    if status >= 500 or code in {"server_error", "server_is_overloaded"}:
        return AnswerFailure(
            "upstream",
            "OpenAI could not serve the answer.",
            retry_after,
        )
    return AnswerFailure(
        "rejected",
        "OpenAI rejected the answer request. Check the server voice diagnostics.",
    )


@dataclass(frozen=True)
class VoiceAnswer:
    text: str
    shortened: bool = False
    usage: dict = field(default_factory=dict, compare=False)


def output_text(body: dict) -> str:
    output = body.get("output")
    if not isinstance(output, list):
        return ""
    return bounded_text(
        " ".join(
            part["text"]
            for item in output
            if isinstance(item, dict)
            and item.get("type") == "message"
            and isinstance(item.get("content"), list)
            for part in item["content"]
            if isinstance(part, dict)
            and part.get("type") == "output_text"
            and isinstance(part.get("text"), str)
        )
    )


def read_answer(body: dict) -> VoiceAnswer:
    status = body.get("status")
    if status == "incomplete":
        details = body.get("incomplete_details")
        if isinstance(details, dict) and details.get("reason") == "max_output_tokens":
            text = output_text(body)
            # Use an explicit sentence boundary, leaving a trailing fragment out of playback.
            for end in re.finditer(r'[.!?]["”’)]*(?=\s|$)', text):
                sentence = text[: end.end()]
                if len(sentence.split()) >= 4:
                    return VoiceAnswer(sentence, shortened=True)
            raise AnswerFailure(
                "output_limit",
                "The answer reached its output limit. Try a shorter or more specific question.",
            )
        raise AnswerFailure(
            "incomplete",
            "OpenAI did not finish the answer. Try rephrasing your question.",
        )
    if status != "completed" or not isinstance(body.get("output"), list):
        raise AnswerFailure(
            "invalid_response",
            "OpenAI did not return a readable, completed answer. Try again.",
        )
    text = output_text(body)
    if not text:
        raise AnswerFailure(
            "no_text", "OpenAI returned no spoken answer. Try rephrasing your question."
        )
    return VoiceAnswer(text)


def usage_counts(body: dict) -> dict:
    usage = body.get("usage")
    if not isinstance(usage, dict):
        return {}
    result = {
        name: usage[name]
        for name in ("input_tokens", "output_tokens")
        if type(usage.get(name)) is int
    }
    details = usage.get("output_tokens_details")
    if isinstance(details, dict) and type(details.get("reasoning_tokens")) is int:
        result["reasoning_tokens"] = details["reasoning_tokens"]
    return result


def bounded_text(text: str) -> str:
    for name in ("OPENAI_API_KEY", "SUPPORTPILOT_REVIEWER_CODE"):
        configured = os.getenv(name, "")
        if len(configured) >= 16:
            text = text.replace(configured, "[credential removed]")
    return text.encode("utf-8", errors="ignore")[:MESSAGE_BYTES].decode("utf-8", errors="ignore").strip()


class OpenAIVoice:
    def __init__(self, key: str):
        self.headers = {"Authorization": f"Bearer {key}"}

    @asynccontextmanager
    async def transcription(self) -> AsyncIterator[ClientConnection]:
        try:
            async with connect(
                "wss://api.openai.com/v1/realtime?intent=transcription",
                additional_headers=self.headers,
                proxy=None,
                open_timeout=8,
                close_timeout=1,
                max_size=65_536,
            ) as socket:
                async with asyncio.timeout(8):
                    await send(
                        socket,
                        "session.update",
                        session={
                            "type": "transcription",
                            "audio": {
                                "input": {
                                    "format": {
                                        "type": "audio/pcm",
                                        "rate": SAMPLE_RATE,
                                    },
                                    "transcription": {"model": TRANSCRIBE_MODEL},
                                    "turn_detection": None,
                                }
                            },
                        },
                    )
                    async for raw in socket:
                        event = json.loads(raw)
                        if event["type"] == "error":
                            raise VoiceProviderError
                        if event["type"] == "session.updated":
                            break
                    else:
                        raise VoiceProviderError
                yield socket
        except (OSError, TimeoutError, WebSocketException, ValueError, KeyError) as exc:
            raise VoiceProviderError from exc

    async def answer(self, messages: list[dict[str, str]]) -> VoiceAnswer:
        started = time.monotonic()
        outcome = "unexpected"
        status = None
        code = None
        rates: dict = {}
        usage: dict = {}
        try:
            async with asyncio.timeout(ANSWER_TIMEOUT):
                async with httpx.AsyncClient(timeout=10, trust_env=False) as client:
                    response = await client.post(
                        "https://api.openai.com/v1/responses",
                        headers=self.headers,
                        json={
                            "model": ANSWER_MODEL,
                            "instructions": SUPPORT_INSTRUCTIONS,
                            "input": messages,
                            "max_output_tokens": ANSWER_TOKENS,
                            "reasoning": {"effort": "minimal"},
                            "store": False,
                        },
                    )
            status = response.status_code
            body = response_object(response)
            rates = {
                name: count
                for name in RATE_HEADERS
                if (count := numeric_header(response.headers.get(name))) is not None
            }
            usage = usage_counts(body)
            code = provider_error_code(body)
            if not response.is_success or code:
                raise classify_rejection(response, code)
            answer = read_answer(body)
            outcome = "shortened_output_limit" if answer.shortened else "completed"
            return replace(answer, usage=usage)
        except asyncio.CancelledError:
            outcome = "cancelled"
            raise
        except AnswerFailure as exc:
            outcome = exc.reason
            if exc.retry_after is not None:
                rates["retry_after_seconds"] = exc.retry_after
            raise
        except (httpx.TimeoutException, TimeoutError) as exc:
            outcome = "timeout"
            raise AnswerFailure(
                outcome, "OpenAI did not answer in time. Try your question again."
            ) from exc
        except httpx.HTTPError as exc:
            outcome = "transport"
            raise AnswerFailure(
                outcome,
                "Could not reach OpenAI for the answer. Check connectivity and try again.",
            ) from exc
        finally:
            logger.info(
                "voice_answer model=%s outcome=%s http_status=%s provider_code=%s elapsed_ms=%d usage=%s limits=%s",
                ANSWER_MODEL,
                outcome,
                status,
                code,
                round((time.monotonic() - started) * 1000),
                usage,
                rates,
            )


async def send(socket: ClientConnection, kind: str, **payload) -> None:
    await socket.send(json.dumps({"type": kind, **payload}))


async def append_audio(socket: ClientConnection, audio: bytes) -> None:
    await send(
        socket,
        "input_audio_buffer.append",
        audio=base64.b64encode(audio).decode("ascii"),
    )
