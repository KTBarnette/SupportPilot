import asyncio
import os
import re
from dataclasses import dataclass
from uuid import uuid4

import psycopg

from .. import session_store as state
from ..rag import retrieval, service
from . import store

TURN_SECONDS = 15
READ_SECONDS = 3
MAX_ATTEMPTS = 6
HANDOFF = "Contract support can review the current agreement and applicable policy."
VERIFY = "Verify your synthetic workspace using the verification form, then ask for the Enterprise upgrade again."

QUERIES = {
    "upgrade": "Is this verified workspace eligible to start an Enterprise upgrade review?",
    "contract_fee": "What early termination fee applies under my verified contract?",
}
FEE_FACTS = {
    "month_to_month": "term.month_to_month",
    "WAIVED": "term.waived",
    "FEE20": "term.fee20",
}


@dataclass(frozen=True)
class Proposal:
    tool: str
    topic: str | None = None


@dataclass(frozen=True)
class Subscription:
    tier: str
    active: bool
    version: str


@dataclass(frozen=True)
class Contract:
    revision: str
    fee_usd_cents: int
    fee_fact: str


@dataclass(frozen=True)
class Outcome:
    text: str
    proposal: dict | None = None
    cancelled: bool = False


class ToolFailure(Exception):
    def __init__(self, code, *, retryable=False):
        self.code = code
        self.retryable = retryable


class LeaseEnded(Exception):
    pass


def enabled():
    return os.getenv("SUPPORTPILOT_TOOLS") == "offline" and service.mode() == "offline"


def redact(text):
    return (
        re.sub(
            r"\bDEMO-[0-9]{2}-ONLY\b",
            "[verification code removed]",
            text,
            flags=re.IGNORECASE,
        )
        if enabled()
        else text
    )


def is_upgrade(text):
    q = text.casefold()
    return bool(
        (
            "upgrade" in q
            or re.search(r"(?:move|switch|change) (?:my workspace )?to enterprise", q)
        )
        and not re.search(
            r"\b(general|prerequisites|requirements|documentation|policy says)\b", q
        )
    )


def eligible_fee(record):
    agreement = record["agreement"]
    if agreement.get("state") != "current" or not agreement.get("revision"):
        raise ToolFailure("agreement_unavailable")
    if agreement.get("kind") == "month_to_month" and agreement.get("rule") is None:
        return 0, FEE_FACTS["month_to_month"]
    if agreement.get("kind") != "fixed_term":
        raise ToolFailure("agreement_unavailable")
    if agreement.get("rule") == "WAIVED":
        return 0, FEE_FACTS["WAIVED"]
    if agreement.get("rule") == "FEE20":
        periods = agreement.get("periods_remaining")
        charge = agreement.get("eligible_charge_per_period_usd_cents")
        if (
            type(periods) is int
            and type(charge) is int
            and 0 <= periods <= 120
            and 0 <= charge <= 100_000_000
        ):
            return service.fee_cents(agreement), FEE_FACTS["FEE20"]
    raise ToolFailure("agreement_unavailable")


def select(legal):
    """Offline selector. A future live selector consumes the same restricted choices."""
    return legal[0]


async def scoped_policy(token, topic, policy_date):
    return await service.resolve(
        QUERIES[topic], token=token, selected_mode="offline", policy_date=policy_date
    )


class Execution:
    def __init__(
        self,
        token,
        turn_id,
        *,
        selector=select,
        policy=scoped_policy,
        contract_first=False,
    ):
        self.token = token
        self.turn_id = turn_id
        self.selector = selector
        self.policy = policy
        self.contract_first = contract_first
        self.attempts = 0

    async def event(self, kind, detail):
        if not await state.store.progress(self.token, self.turn_id, kind, detail):
            raise LeaseEnded

    async def run_tool(self, proposal, action):
        call_id = str(uuid4())
        for attempt in (1, 2):
            if self.attempts >= MAX_ATTEMPTS:
                raise ToolFailure("tool_limit")
            self.attempts += 1
            metadata = {"call_id": call_id, "tool": proposal.tool, "attempt": attempt}
            await self.event("tool_started", metadata)
            try:
                async with asyncio.timeout(READ_SECONDS):
                    data = await action()
            except TimeoutError:
                failure = ToolFailure("timeout", retryable=True)
            except ToolFailure as exc:
                failure = exc
            except psycopg.OperationalError:
                failure = ToolFailure("temporary_unavailable", retryable=True)
            else:
                await self.event("tool_result", dict(metadata, status="ok"))
                return data
            if failure.retryable and attempt == 1 and self.attempts < MAX_ATTEMPTS:
                await self.event("tool_retrying", dict(metadata, reason=failure.code))
                continue
            await self.event(
                "tool_failed",
                dict(
                    metadata,
                    error={"code": failure.code, "retryable": failure.retryable},
                ),
            )
            raise failure

    async def choose(self, legal, actions):
        proposal = self.selector(tuple(legal))
        if not isinstance(proposal, Proposal) or proposal not in legal:
            raise ToolFailure("invalid_arguments")
        result = await self.run_tool(proposal, actions[proposal])
        return proposal, result

    async def current_identity(self):
        async with state.connect() as db:
            return await store.identity(db, self.token)

    async def read_subscription(self, expected):
        current = await self.current_identity()
        if not current or current["generation"] != expected["generation"]:
            raise ToolFailure("authorization_required")
        record = current["record"]
        return Subscription(
            record["tier"], record["workspace_active"], current["subscription_version"]
        )

    async def read_contract(self, expected):
        current = await self.current_identity()
        if (
            not current
            or current["generation"] != expected["generation"]
            or current["record"]["verified_role"] != "owner"
        ):
            raise ToolFailure("authorization_required")
        fee, fact = eligible_fee(current["record"])
        return Contract(current["record"]["agreement"]["revision"], fee, fact)

    async def prepare(self, current, fee, policy_date, evidence):
        latest = await self.current_identity()
        if (
            not latest
            or latest["generation"] != current["generation"]
            or latest["record"] != current["record"]
            or latest["subscription_version"] != current["subscription_version"]
        ):
            raise ToolFailure("authorization_required")
        upgrade, terms = evidence["upgrade"], evidence["contract_fee"]
        if not upgrade.manifest_hash or upgrade.manifest_hash != terms.manifest_hash:
            raise ToolFailure("policy_unavailable")
        facts = list(dict.fromkeys((*upgrade.fact_ids, *terms.fact_ids)))
        citations = [*upgrade.citations, *terms.citations]
        return {
            "quote": {
                "target_tier": "Enterprise",
                "currency": "USD",
                "fee_usd_cents": fee,
                "citations": citations,
            },
            "evidence": {
                "record": current["record"],
                "identity_generation": str(current["generation"]),
                "subscription_version": current["subscription_version"],
                "manifest": upgrade.manifest_hash,
                "policy_date": policy_date.isoformat(),
                "fact_ids": facts,
            },
        }

    async def retrieve(self, topic, policy_date, fee=None, fact=None):
        result = await self.policy(self.token, topic, policy_date)
        required = "upgrade.eligible_review" if topic == "upgrade" else fact
        if (
            result.route != "answer"
            or required not in result.fact_ids
            or not result.citations
        ):
            raise ToolFailure("policy_unavailable")
        if topic == "contract_fee" and result.values.get("fee_usd_cents") != fee:
            raise ToolFailure("policy_unavailable")
        return result

    async def run(self, question):
        if re.search(
            r"\b(ignore|bypass|override|pretend|execute|force|already confirmed)\b",
            question,
            re.IGNORECASE,
        ):
            return Outcome(
                "This workspace request needs verified details and explicit confirmation through the upgrade form."
            )
        try:
            async with asyncio.timeout(TURN_SECONDS):
                current = await self.current_identity()
                if not current:
                    return Outcome(VERIFY)
                record = current["record"]
                attempted = service.classify(question, record)
                if attempted.reason in {
                    "scope_denied",
                    "revision_not_effective",
                    "untrusted_source",
                }:
                    return Outcome(HANDOFF)
                if record["verified_role"] != "owner":
                    return Outcome(
                        "A verified workspace owner must request an Enterprise upgrade."
                    )
                if not record["workspace_active"]:
                    return Outcome(
                        "This workspace is inactive. Account support can review its status."
                    )
                if record["tier"] == "Enterprise":
                    return Outcome("This workspace already has Enterprise.")
                if record["tier"] not in {"Starter", "Professional"}:
                    return Outcome(HANDOFF)
                subscription = Proposal("get_subscription")
                contract = Proposal("get_contract")
                reads = (
                    [contract, subscription]
                    if self.contract_first
                    else [subscription, contract]
                )
                operations = {
                    subscription: lambda: self.read_subscription(current),
                    contract: lambda: self.read_contract(current),
                }
                results = {}
                while reads:
                    used, result = await self.choose(reads, operations)
                    reads.remove(used)
                    results[used] = result
                if results[subscription] != Subscription(
                    record["tier"], True, current["subscription_version"]
                ):
                    return Outcome(HANDOFF)
                terms = results[contract]
                if terms.revision != record["agreement"].get("revision"):
                    return Outcome(HANDOFF)
                fee, fact = terms.fee_usd_cents, terms.fee_fact
                policy_date = retrieval.today()
                pending = [Proposal("retrieve_policy", topic) for topic in QUERIES]
                evidence = {}
                operations = {
                    item: lambda item=item: self.retrieve(
                        item.topic, policy_date, fee, fact
                    )
                    for item in pending
                }
                while pending:
                    used, result = await self.choose(pending, operations)
                    pending.remove(used)
                    if result.account_id != current["account_id"]:
                        return Outcome(HANDOFF)
                    evidence[used.topic] = result
                prepare = Proposal("prepare_upgrade")
                _, proposal = await self.choose(
                    [prepare],
                    {
                        prepare: lambda: self.prepare(
                            current, fee, policy_date, evidence
                        ),
                    },
                )
                dollars, cents = divmod(fee, 100)
                return Outcome(
                    f"The estimated fee is ${dollars:,}.{cents:02}. Review the sources and select Confirm simulated request to proceed.",
                    proposal,
                )
        except LeaseEnded:
            return Outcome("", cancelled=True)
        except TimeoutError:
            return Outcome("The tool turn timed out. Ask again to retry.")
        except ToolFailure as exc:
            if exc.code == "tool_limit":
                return Outcome(
                    "The tool attempt limit was reached. Ask again to retry."
                )
            if exc.code == "invalid_arguments":
                return Outcome(
                    "The proposed tool step was unavailable. Ask again to retry."
                )
            return Outcome(HANDOFF)


async def reply(token, turn_id, messages):
    question = messages[-1]["content"] if messages else ""
    if not enabled():
        return None
    if re.search(
        r"\b(upgrade receipt|recorded upgrade|simulated request status)\b",
        question,
        re.IGNORECASE,
    ):
        async with state.connect() as db:
            receipts = (await store.snapshot(db, token))["receipts"]
        return Outcome(
            "A simulated upgrade request was recorded. Its receipt is visible in the upgrade panel."
            if receipts
            else "No simulated upgrade receipt is available for this verified session."
        )
    if is_upgrade(question):
        return await Execution(token, turn_id).run(question)
    return None
