import asyncio
import json

import httpx
import pytest

from supportpilot.tools.planner import PlannerFailure, ResponsesPlanner, decision

LEGAL = (("get_contract", None), ("retrieve_policy", "contract_fee"))


def response(name="get_contract", arguments="{}", other=()):
    return {
        "status": "completed",
        "output": [
            {"type": "function_call", "name": name, "arguments": arguments},
            *other,
        ],
        "usage": {"input_tokens": 123, "output_tokens": 15},
    }


@pytest.mark.parametrize(
    "payload",
    [
        response("create_upgrade_request"),
        response("stop_review"),
        response("get_subscription"),
        response("get_contract", '{"workspace":"unverified"}'),
        response("retrieve_policy", '{"topic":"upgrade"}'),
        response("retrieve_policy", '{"topic":"upgrade","topic":"contract_fee"}'),
        response("retrieve_policy", '{"topic":[]}'),
        response("get_contract", "[]"),
        response("get_contract", "{"),
        response(
            other=(
                {"type": "function_call", "name": "get_contract", "arguments": "{}"},
            )
        ),
        response(other=({"type": "message"},)),
        {"status": "incomplete", "output": []},
    ],
)
def test_malformed_repeated_and_unauthorized_proposals_fail_closed(payload):
    with pytest.raises(PlannerFailure, match="planner_invalid"):
        decision(payload, LEGAL)


def test_responses_wire_exposes_only_legal_functions_and_structured_context():
    observed = []

    def send(request):
        body = json.loads(request.content)
        assert "api.openai.com" == request.url.host
        assert body["model"] == "gpt-6-luna"
        assert body["reasoning"] == {"effort": "none"}
        assert json.loads(body["input"]) == {
            "request_kind": "enterprise_upgrade_estimate",
            "request_focus": "agreement",
            "completed_checks": [{"tool": "verify_identity"}],
        }
        assert body["store"] is False and body["parallel_tool_calls"] is False
        assert body["tool_choice"] == "required"
        tools = {tool["name"]: tool for tool in body["tools"]}
        assert set(tools) == {"get_contract", "retrieve_policy"}
        assert all(
            tool["strict"] and tool["parameters"]["additionalProperties"] is False
            for tool in tools.values()
        )
        assert tools["retrieve_policy"]["parameters"]["properties"]["topic"][
            "enum"
        ] == ["contract_fee"]
        observed.append(body)
        return httpx.Response(
            200, json=response("retrieve_policy", '{"topic":"contract_fee"}')
        )

    planner = ResponsesPlanner(
        "synthetic-provider-auth", transport=httpx.MockTransport(send)
    )
    chosen, usage = asyncio.run(
        planner.choose(
            legal=LEGAL,
            focus="agreement",
            completed=[{"tool": "verify_identity"}],
        )
    )
    assert chosen == ("retrieve_policy", "contract_fee")
    assert usage["input_tokens"] == 123 and usage["output_tokens"] == 15
    assert len(observed) == 1


@pytest.mark.parametrize("failure", ["http", "timeout", "oversized"])
def test_no_retry_on_provider_failure(failure):
    requests = []

    def send(request):
        requests.append(request)
        if failure == "timeout":
            raise httpx.ReadTimeout("fixture")
        return (
            httpx.Response(429)
            if failure == "http"
            else httpx.Response(200, content=b"x" * 24_001)
        )

    planner = ResponsesPlanner(
        "synthetic-provider-auth", transport=httpx.MockTransport(send)
    )
    with pytest.raises(PlannerFailure):
        asyncio.run(planner.choose(legal=LEGAL, focus="upgrade", completed=[]))
    assert len(requests) == 1


def test_rejected_selection_preserves_provider_usage():
    planner = ResponsesPlanner(
        "synthetic-provider-auth",
        transport=httpx.MockTransport(
            lambda _: httpx.Response(200, json=response("stop_review"))
        ),
    )
    with pytest.raises(PlannerFailure, match="planner_invalid") as failure:
        asyncio.run(planner.choose(legal=LEGAL, focus="upgrade", completed=[]))
    assert failure.value.usage["input_tokens"] == 123
    assert failure.value.usage["output_tokens"] == 15


def test_missing_provider_usage_is_explicit():
    payload = response()
    del payload["usage"]
    planner = ResponsesPlanner(
        "synthetic-provider-auth",
        transport=httpx.MockTransport(lambda _: httpx.Response(200, json=payload)),
    )
    chosen, usage = asyncio.run(
        planner.choose(legal=LEGAL, focus="upgrade", completed=[])
    )
    assert chosen == ("get_contract", None)
    assert usage == {
        "model": "gpt-6-luna",
        "usage_source": "planner",
        "usage_status": "unavailable",
    }
