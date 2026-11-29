import asyncio
import os
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from functools import partial

import psycopg

from .embeddings import EmbeddingUnavailable
from .intent import classify, handoff
from .retrieval import PostgresPolicy, today

CONFIDENCE = {"offline": 0.10, "live": 0.70}
CONFLICT_MARGIN = 0.06
repo = PostgresPolicy()

QUESTIONS = {
    "invoice_correction_or_refund": "Are you asking to correct the invoice, or to request a refund?",
    "whole_workspace_or_single_record": "Was an entire workspace deleted, or an individual record?",
    "scheduled_csv_or_api": "Do you need a scheduled CSV or an API export?",
    "which_setting_or_workflow": "Which workspace setting or support workflow do you want to change?",
    "which_deadline": "Which deadline do you mean?",
}
HANDOFF = {
    "account_support": "Contact account support to review the workspace and access.",
    "billing_support": "Contact billing support for a policy or invoice review.",
    "contract_support": "Contact contract support to check the current agreement.",
    "security_support": "Report the issue to security support.",
}
TOPIC_SUPPORT = {
    "billing_correction": "billing_support",
    "refund": "billing_support",
    "contract_fee": "contract_support",
    "upgrade": "contract_support",
    "access": "account_support",
    "plan_limits": "account_support",
    "workspace_deletion": "account_support",
    "security": "security_support",
}
REASONS = {
    "verification_required": "Workspace verification is required for this detail.",
    "agreement_unavailable": "A current verified agreement is unavailable.",
    "agreement_rule_unknown": "The current agreement does not establish a supported fee rule.",
    "conflicting_evidence": "Applicable policy sources conflict.",
    "retrieval_unavailable": "The policy source is temporarily unavailable.",
    "out_of_scope": "No approved policy covers that request.",
    "recovery_window_elapsed": "That timing requires an account support review.",
    "scope_denied": "This session cannot access the requested workspace or plan information.",
    "unsupported_action": "This request requires an authorized support review.",
    "revision_not_effective": "The requested policy revision is outside its effective period.",
    "untrusted_source": "The referenced text is outside the approved policy library.",
    "low_confidence": "I could not identify a reliable policy match.",
    "missing_fact": "The applicable policy does not establish that answer.",
    "missing_fee_fields": "The verified agreement lacks the values required to quote a fee.",
}


@dataclass(frozen=True)
class Result:
    route: str
    text: str
    reason: str = ""
    next_step: str = ""
    fact_ids: tuple = ()
    citations: tuple = ()
    source_ids: tuple = ()
    values: dict = field(default_factory=dict)
    account_id: str | None = None
    manifest_hash: str | None = None


def mode():
    value = os.getenv("SUPPORTPILOT_RAG_MODE")
    return value if value in {"offline", "live"} else None


def terminal(intent):
    if intent.outcome == "clarify":
        text = QUESTIONS[intent.next_step]
    elif intent.outcome == "memory":
        text = ""
    else:
        text = f"{REASONS[intent.reason]} {HANDOFF.get(intent.next_step, 'Support can review your request.')}"
    return Result(intent.outcome, text, intent.reason, intent.next_step)


def holds(predicate, account):
    if not account:
        return False
    agreement = account.get("agreement", {})
    kind = agreement.get("kind")
    rule = agreement.get("rule")
    current = agreement.get("state") == "current" and bool(agreement.get("revision"))
    return {
        "verified_tier": account.get("tier")
        in {"Starter", "Professional", "Enterprise"},
        "verified_enterprise": account.get("tier") == "Enterprise",
        "verified_owner": account.get("verified_role") == "owner",
        "active_workspace": account.get("workspace_active") is True,
        "current_agreement": current,
        "verified_agreement": current,
        "tier_starter_or_professional": account.get("tier")
        in {"Starter", "Professional"},
        "fee20": kind == "fixed_term" and rule == "FEE20",
        "waived": kind == "fixed_term" and rule == "WAIVED",
        "month_to_month": kind == "month_to_month",
        "valid_fee_fields": all(
            type(agreement.get(name)) is int and agreement[name] >= 0
            for name in ("periods_remaining", "eligible_charge_per_period_usd_cents")
        ),
    }.get(predicate, False)


def fee_cents(agreement):
    basis = (
        agreement["periods_remaining"]
        * agreement["eligible_charge_per_period_usd_cents"]
    )
    return int(
        (Decimal(basis) * Decimal("0.20")).quantize(Decimal(1), rounding=ROUND_HALF_UP)
    )


async def resolve(
    question,
    *,
    token,
    selected_mode,
    key=None,
    policy_date=None,
    repository=None,
    report_usage=None,
):
    repository = repository or repo
    policy_date = policy_date or today()
    try:
        async with asyncio.timeout(6):
            account = await repository.account(token)
            intent = classify(question, account)
            if intent.outcome != "answer":
                return terminal(intent)
            target = TOPIC_SUPPORT.get(intent.topic, "")
            ranked = await repository.search(
                question=question,
                intent=intent,
                account=account,
                policy_date=policy_date,
                mode=selected_mode,
                key=key,
                **({"report_usage": report_usage} if report_usage is not None else {}),
            )
            approved = [item for item in ranked if item.trusted]
            if ranked and not approved:
                return terminal(handoff("untrusted_source", target))
            if len({item.policy_id for item in approved}) != len(
                {(item.policy_id, item.revision) for item in approved}
            ):
                return terminal(handoff("conflicting_evidence", target))
            if not approved or approved[0].similarity < CONFIDENCE[selected_mode]:
                return terminal(handoff("low_confidence", target))

            source_ids = tuple(item.chunk_id for item in approved)
            available = await repository.facts(source_ids)
            # Select the exact facet mapped by the router. The eligible revision
            # chooses the invoice-window fact, including the server-clock boundary.
            if intent.facet == "invoice.window":
                selected = [
                    fact
                    for fact in available
                    if fact["fact_id"].startswith("invoice.")
                    and fact["fact_id"].endswith(".window")
                ]
            else:
                selected = [
                    fact for fact in available if fact["fact_id"] == intent.facet
                ]
            if len(selected) != 1:
                return terminal(
                    handoff(
                        "conflicting_evidence" if selected else "missing_fact", target
                    )
                )
            fact = selected[0]
            item = next(
                (source for source in approved if source.chunk_id == fact["chunk_id"]),
                None,
            )
            if (
                not item
                or not fact["evidence"]
                or not all(span in item.body for span in fact["evidence"])
            ):
                return terminal(handoff("missing_fact", target))
            if item.similarity < CONFIDENCE[selected_mode]:
                return terminal(handoff("low_confidence", target))
            if any(
                other.policy_id != item.policy_id
                and other.similarity >= item.similarity - CONFLICT_MARGIN
                for other in approved
            ):
                return terminal(handoff("low_confidence", target))
            if not all(holds(predicate, account) for predicate in fact["requires"]):
                reason = (
                    "missing_fee_fields"
                    if "valid_fee_fields" in fact["requires"]
                    else "missing_fact"
                )
                return terminal(handoff(reason, target))

            text = fact["answer"]
            citations = [
                {
                    "kind": "policy",
                    "id": item.chunk_id,
                    "title": item.title,
                    "revision": item.revision,
                    "section": item.heading,
                }
            ]
            values = {}
            if intent.topic == "contract_fee":
                agreement = account["agreement"]
                cents = fee_cents(agreement) if fact["fact_id"] == "term.fee20" else 0
                values["fee_usd_cents"] = cents
                text = text.replace("${fee_usd}", f"${Decimal(cents) / 100:.2f}")
                citations.append(
                    {
                        "kind": "agreement",
                        "id": "verified-agreement",
                        "title": "Verified synthetic agreement",
                        "revision": agreement["revision"],
                        "section": "Early termination",
                    }
                )
            return Result(
                "answer",
                text,
                fact_ids=(fact["fact_id"],),
                citations=tuple(citations),
                source_ids=source_ids,
                values=values,
                account_id=account["account_id"] if account else None,
                manifest_hash=item.manifest_hash,
            )
    except (psycopg.Error, EmbeddingUnavailable, TimeoutError, KeyError):
        return terminal(
            handoff(
                "retrieval_unavailable",
                TOPIC_SUPPORT.get(intent.topic, "") if "intent" in locals() else "",
            )
        )


async def policy_reply(token, turn_id, messages, key):
    from supportpilot import session_store as state
    from supportpilot.observability import note

    selected_mode = mode()
    if not selected_mode:
        return None
    if not await state.store.progress(token, turn_id, "retrieval_started", {}):
        return Result("cancelled", "")
    result = await resolve(
        messages[-1]["content"],
        token=token,
        selected_mode=selected_mode,
        key=key,
        report_usage=partial(note, token, turn_id, "provider_usage")
        if selected_mode == "live"
        else None,
    )
    if result.route == "memory":
        if selected_mode == "offline":
            return Result(
                "clarify",
                "Policy test mode can answer synthetic support-policy questions.",
            )
        return None
    await state.store.progress(
        token,
        turn_id,
        "evidence_checked",
        {
            "sources": list(result.source_ids),
            "route": result.route,
            "reason": result.reason,
        },
    )
    return result
