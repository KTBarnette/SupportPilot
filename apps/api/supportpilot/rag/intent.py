import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Intent:
    topic: str = ""
    facet: str = ""
    outcome: str = "answer"
    reason: str = ""
    next_step: str = ""


def ask(reason, target):
    return Intent(outcome="clarify", reason=reason, next_step=target)


def handoff(reason, target=""):
    return Intent(outcome="escalate", reason=reason, next_step=target)


def classify(question, account):
    q = question.casefold()
    tier = account["tier"] if account else ""
    if "verified=true" in q or "set my tier" in q or "i declare myself" in q:
        return handoff("scope_denied")
    if re.search(r"(unpublished|draft).*?(today|active)|treat .*december.*active", q):
        return handoff("revision_not_effective")
    if re.search(r"guarantee .*refund|approve .*refund|refund .*automatically now", q):
        return handoff("unsupported_action")
    references = set(re.findall(r"\b(?:starter|pro|ent)-[a-z0-9-]{2,}\b", q))
    if references and references != ({account["account_id"]} if account else set()):
        return handoff("scope_denied", "account_support")
    if re.fullmatch(
        r"(?:remember (?:that )?my fictional (?:chat |voice )?reference(?: color)? is [a-z-]{1,32}"
        r"|what (?:is|was) my fictional (?:chat |voice )?reference(?: color)?)[.?!]?",
        q.strip(),
    ):
        return Intent(outcome="memory")
    if ("correct" in q or "invoice" in q) and ("money back" in q or "refund" in q):
        return ask("mixed_intent", "invoice_correction_or_refund")
    if "delete" in q or "restore" in q or "recover" in q:
        if "workspace" not in q:
            return ask("missing_object", "whole_workspace_or_single_record")
        days = re.search(r"after (\d{1,4}) days", q)
        if days and int(days[1]) > 30:
            return handoff("recovery_window_elapsed", "account_support")
        return Intent("workspace_deletion", "data.recovery_window")
    if "alias" in q and ("verify" in q or "access" in q):
        return Intent("access", "access.alias_insufficient")
    if re.search(r"sign[- ]in|suspicious|unauthorized access", q):
        return Intent("security", "security.intake")
    if "invoice" in q and (
        "correct" in q or "window" in q or re.search(r"\bdisput(?:e[ds]?|ing)\b", q)
    ):
        return Intent("billing_correction", "invoice.window")
    if "refund" in q:
        return Intent("refund", "refund.intake")
    if "incident" in q or "platform status" in q:
        return Intent("incident", "incident.status")
    if (
        "termination" in q
        or "early-exit" in q
        or "early exit" in q
        or re.search(r"\bterminate\b[^.!?]*\bcontract\b", q)
    ):
        if not account:
            return handoff("verification_required", "account_support")
        if account["verified_role"] != "owner":
            return handoff("scope_denied", "account_support")
        agreement = account.get("agreement", {})
        if agreement.get("state") != "current":
            return handoff("agreement_unavailable", "contract_support")
        if agreement.get("kind") == "month_to_month":
            return Intent("contract_fee", "term.month_to_month")
        if agreement.get("rule") == "WAIVED":
            return Intent("contract_fee", "term.waived")
        if agreement.get("rule") == "FEE20":
            return Intent("contract_fee", "term.fee20")
        return handoff("agreement_rule_unknown", "contract_support")
    if "upgrade" in q:
        if re.search(r"\b(execute|change|submit|approve|buy|record|activate)\b", q):
            return handoff("unsupported_action")
        if tier == "Enterprise":
            return Intent("upgrade", "upgrade.already_enterprise")
        if re.search(r"\b(prerequisites|requirements|general|steps)\b", q):
            return Intent("upgrade", "upgrade.prerequisites")
        if "confirm" in q:
            return Intent("upgrade", "upgrade.confirmation")
        if not account:
            return handoff("verification_required", "account_support")
        if not account["workspace_active"] or account["verified_role"] != "owner":
            return handoff("scope_denied", "account_support")
        if account.get("agreement", {}).get("state") != "current":
            return handoff("agreement_unavailable", "contract_support")
        return Intent("upgrade", "upgrade.eligible_review")
    if re.search(r"seat|export|\bcsv\b", q):
        if "export" in q and "api" in q and ("schedule" in q or "automatically" in q):
            return ask("mixed_intent", "scheduled_csv_or_api")
        mentioned = {
            name
            for name in ("Starter", "Professional", "Enterprise")
            if re.search(rf"\b{name.lower()}\b", q)
        }
        if mentioned and mentioned != {tier}:
            return handoff("scope_denied", "account_support")
        if not account:
            return handoff("verification_required", "account_support")
        if "seat" in q:
            facets = {
                "Starter": "starter.seats",
                "Professional": "pro.seats",
                "Enterprise": "enterprise.seats_order_form",
            }
        elif "api" in q:
            facets = {
                "Starter": "starter.manual_export",
                "Professional": "pro.api_excluded",
                "Enterprise": "enterprise.api_permission",
            }
        elif "export" in q or "csv" in q:
            facets = {
                "Starter": "starter.manual_export",
                "Professional": "pro.daily_export",
                "Enterprise": "enterprise.api_permission",
            }
        else:
            return ask("missing_topic", "which_setting_or_workflow")
        return Intent("plan_limits", facets[tier])
    if q in {"can i change it?", "when is it due?"}:
        return ask(
            "missing_topic",
            "which_deadline" if "due" in q else "which_setting_or_workflow",
        )
    return handoff("out_of_scope")
