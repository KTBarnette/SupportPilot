"""Stateless Responses function selection over server-authorized synthetic tools."""

import json
from collections import defaultdict

import httpx

from ..observability import usage_fields
from ..voice_provider import ANSWER_MODEL, usage_counts

URL = "https://api.openai.com/v1/responses"
MAX_RESPONSE_BYTES = 24_000
MAX_STEPS = 6
MAX_OUTPUT_TOKENS = 192
INSTRUCTIONS = (
    "Select exactly one of the supplied tools for this fictional support request. "
    "Use only authorized choices, the normalized request focus and the supplied "
    "redacted results. Read the agreement first when the customer emphasizes fees. "
    "Read the subscription first when the customer emphasizes their plan. "
    "If the intent or evidence is insufficient, choose stop_review. "
    "Tool selection never records a change, verifies a credential, or confirms an action."
)
DESCRIPTIONS = {
    "verify_identity": "Check the status of the existing server-verified identity.",
    "get_subscription": "Look up the current verified subscription.",
    "get_contract": "Look up the current verified agreement.",
    "retrieve_policy": "Check the approved policy for the specified topic.",
    "prepare_upgrade": "Prepare an estimate for review, without executing or confirming a change.",
    "stop_review": "End the workflow and hand the request to support.",
}


class PlannerFailure(Exception):
    def __init__(self, reason):
        self.reason = reason


def unique_json(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate field")
    return result


def definitions(legal):
    names = defaultdict(list)
    for name, topic in legal:
        names[name].append(topic)
    names["stop_review"] = [None]
    return [
        {
            "type": "function",
            "name": name,
            "description": DESCRIPTIONS[name],
            "strict": True,
            "parameters": {
                "type": "object",
                "properties": {"topic": {"type": "string", "enum": topics}}
                if name == "retrieve_policy"
                else {},
                "required": ["topic"] if name == "retrieve_policy" else [],
                "additionalProperties": False,
            },
        }
        for name, topics in names.items()
    ]


def decision(payload, legal):
    if not isinstance(payload, dict) or payload.get("status") != "completed":
        raise PlannerFailure("planner_invalid")
    output = payload.get("output")
    if not isinstance(output, list) or not all(
        isinstance(item, dict) for item in output
    ):
        raise PlannerFailure("planner_invalid")
    calls = [item for item in output if item.get("type") == "function_call"]
    if len(calls) != 1 or any(
        item.get("type") not in ("function_call", "reasoning") for item in output
    ):
        raise PlannerFailure("planner_invalid")
    call = calls[0]
    name = call.get("name")
    raw = call.get("arguments")
    if not isinstance(name, str) or not isinstance(raw, str) or len(raw) > 160:
        raise PlannerFailure("planner_invalid")
    try:
        args = json.loads(raw, object_pairs_hook=unique_json)
    except (ValueError, RecursionError):
        raise PlannerFailure("planner_invalid") from None
    if not isinstance(args, dict):
        raise PlannerFailure("planner_invalid")
    if name == "retrieve_policy":
        if set(args) != {"topic"} or not isinstance(args["topic"], str):
            raise PlannerFailure("planner_invalid")
        topic = args["topic"]
    elif args:
        raise PlannerFailure("planner_invalid")
    else:
        topic = None
    if name == "stop_review":
        raise PlannerFailure("planner_stopped")
    if (name, topic) not in legal:
        raise PlannerFailure("planner_invalid")
    return name, topic


class ResponsesPlanner:
    def __init__(self, key, *, transport=None):
        self.key = key
        self.transport = transport

    async def choose(self, *, legal, focus, completed):
        request = {
            "model": ANSWER_MODEL,
            "instructions": INSTRUCTIONS,
            "input": json.dumps(
                {
                    "request_focus": focus,
                    "completed_checks": completed,
                },
                ensure_ascii=True,
            ),
            "tools": definitions(legal),
            "tool_choice": "required",
            "parallel_tool_calls": False,
            "max_output_tokens": MAX_OUTPUT_TOKENS,
            "reasoning": {"effort": "minimal"},
            "store": False,
        }
        try:
            async with (
                httpx.AsyncClient(
                    timeout=3, trust_env=False, transport=self.transport
                ) as client,
                client.stream(
                    "POST",
                    URL,
                    headers={"Authorization": f"Bearer {self.key}"},
                    json=request,
                ) as reply,
            ):
                if reply.status_code != 200:
                    raise PlannerFailure("planner_unavailable")
                result = bytearray()
                async for chunk in reply.aiter_bytes(chunk_size=4096):
                    if len(result) + len(chunk) > MAX_RESPONSE_BYTES:
                        raise PlannerFailure("planner_invalid")
                    result.extend(chunk)
            payload = json.loads(result, object_pairs_hook=unique_json)
        except httpx.TimeoutException:
            raise PlannerFailure("planner_timeout") from None
        except httpx.HTTPError:
            raise PlannerFailure("planner_unavailable") from None
        except (ValueError, RecursionError):
            raise PlannerFailure("planner_invalid") from None
        return decision(payload, legal), usage_fields(usage_counts(payload))
