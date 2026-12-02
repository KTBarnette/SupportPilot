import asyncio
import json
from collections.abc import AsyncIterator

import httpx

from .voice_provider import (
    ANSWER_MODEL,
    SUPPORT_INSTRUCTIONS,
    AnswerFailure,
    classify_rejection,
    provider_error_code,
    response_object,
    usage_counts,
)

CHAT_TOKENS = 384
CHAT_INSTRUCTIONS = (
    SUPPORT_INSTRUCTIONS
    + " If asked for generic support-ticket guidance, titles, or templates, provide "
    "clearly illustrative examples. Examples must not assert product policies or "
    "describe real tickets or accounts."
)


async def stream_answer(
    key: str, messages: list[dict[str, str]], *, on_usage=None
) -> AsyncIterator[str]:
    try:
        async with (
            httpx.AsyncClient(timeout=10, trust_env=False) as client,
            client.stream(
                "POST",
                "https://api.openai.com/v1/responses",
                headers={"Authorization": f"Bearer {key}"},
                json={
                    "model": ANSWER_MODEL,
                    "instructions": CHAT_INSTRUCTIONS,
                    "input": messages,
                    "max_output_tokens": CHAT_TOKENS,
                    "reasoning": {"effort": "none"},
                    "store": False,
                    "stream": True,
                },
            ) as response,
        ):
            if not response.is_success:
                await response.aread()
                raise classify_rejection(
                    response, provider_error_code(response_object(response))
                )

            data = []
            async for line in response.aiter_lines():
                if line.startswith("data:"):
                    data.append(line[5:].lstrip(" "))
                    continue
                if line or not data:
                    continue
                raw = "\n".join(data)
                data.clear()
                if raw == "[DONE]":
                    break
                event = json.loads(raw)
                kind = event.get("type")
                if kind == "response.output_text.delta" and isinstance(
                    event.get("delta"), str
                ):
                    yield event["delta"]
                elif kind == "response.completed":
                    completed = event.get("response")
                    if on_usage and isinstance(completed, dict):
                        on_usage(usage_counts(completed))
                    return
                elif kind in {"response.incomplete", "response.failed", "error"}:
                    raise AnswerFailure(
                        "stream_incomplete",
                        "The provider could not finish the reply. Try again.",
                    )
    except asyncio.CancelledError:
        raise
    except httpx.TimeoutException as exc:
        raise AnswerFailure(
            "timeout", "The provider timed out. Send your message again."
        ) from exc
    except (httpx.HTTPError, ValueError, AttributeError) as exc:
        raise AnswerFailure(
            "stream_interrupted",
            "The provider connection dropped. Send your message again.",
        ) from exc
    raise AnswerFailure(
        "stream_interrupted", "The provider stream ended before the reply completed."
    )
