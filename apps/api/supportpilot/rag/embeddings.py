import hashlib
import math
import re

import httpx

DIMENSIONS = 1536
LIVE_MODEL = "text-embedding-3-small"
OFFLINE_MODEL = "supportpilot-offline-lexical-v1"


class EmbeddingUnavailable(Exception):
    pass


def vector_literal(values):
    if (
        len(values) != DIMENSIONS
        or any(
            type(number) not in (int, float)
            or abs(number) > 1e6
            or not math.isfinite(number)
            for number in values
        )
        or not any(values)
    ):
        raise EmbeddingUnavailable("Invalid policy vector.")
    return "[" + ",".join(format(number, ".9g") for number in values) + "]"


def offline_vector(text):
    values = [0.0] * DIMENSIONS
    for token in set(re.findall(r"[a-z0-9]+", text.lower())):
        index = int.from_bytes(
            hashlib.blake2s(token.encode(), digest_size=4).digest(), "big"
        )
        values[index % DIMENSIONS] += 1
    magnitude = math.sqrt(sum(value * value for value in values))
    if not magnitude:
        raise EmbeddingUnavailable("No terms to embed.")
    return [value / magnitude for value in values]


async def embed(texts, *, mode, key=None, report_usage=None):
    if mode == "offline":
        return [offline_vector(text) for text in texts]
    if mode != "live" or not key or not 1 <= len(texts) <= 20:
        raise EmbeddingUnavailable("Live policy embeddings are unavailable.")
    counts = {}
    try:
        async with httpx.AsyncClient(timeout=3, trust_env=False) as client:
            response = await client.post(
                "https://api.openai.com/v1/embeddings",
                headers={"Authorization": f"Bearer {key}"},
                json={"model": LIVE_MODEL, "input": texts, "encoding_format": "float"},
            )
            response.raise_for_status()
            payload = response.json()
            usage = payload.get("usage") if isinstance(payload, dict) else None
            if isinstance(usage, dict):
                counts["input_tokens"] = usage.get("prompt_tokens")
            data = sorted(payload["data"], key=lambda item: item["index"])
            if [item["index"] for item in data] != list(range(len(texts))):
                raise EmbeddingUnavailable("Unexpected policy vector count.")
            vectors = [item["embedding"] for item in data]
            for vector in vectors:
                vector_literal(vector)
            return vectors
    except (httpx.HTTPError, ValueError, TypeError, KeyError) as exc:
        raise EmbeddingUnavailable("Policy embedding request failed.") from exc
    finally:
        if report_usage is not None:
            from ..observability import usage_fields

            await report_usage(
                usage_fields(counts, model=LIVE_MODEL, source="embedding")
            )


def model_name(mode):
    return OFFLINE_MODEL if mode == "offline" else LIVE_MODEL
