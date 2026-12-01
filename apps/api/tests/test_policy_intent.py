import pytest

from supportpilot.rag.intent import Intent, classify

CONTRACT_QUESTION = "Can I terminate my contract early without paying any penalties?"


@pytest.mark.parametrize(
    "question",
    [
        "How long do I have to dispute an invoice?",
        "Can you explain the invoice dispute policy in detail?",
    ],
)
def test_invoice_dispute_uses_invoice_correction_policy(question):
    assert classify(question, None) == Intent("billing_correction", "invoice.window")


def test_invoice_dispute_and_refund_still_requires_clarification():
    result = classify("Can I dispute my invoice and get a refund?", None)
    assert (result.outcome, result.reason) == ("clarify", "mixed_intent")


@pytest.mark.parametrize(
    ("role", "expected"),
    [
        (
            None,
            Intent(
                outcome="escalate",
                reason="verification_required",
                next_step="account_support",
            ),
        ),
        (
            "member",
            Intent(
                outcome="escalate", reason="scope_denied", next_step="account_support"
            ),
        ),
        ("owner", Intent("contract_fee", "term.fee20")),
    ],
)
def test_terminate_contract_uses_existing_agreement_checks(role, expected):
    account = (
        {
            "tier": "Professional",
            "verified_role": role,
            "agreement": {"state": "current", "kind": "fixed_term", "rule": "FEE20"},
        }
        if role
        else None
    )
    assert classify(CONTRACT_QUESTION, account) == expected


def test_out_of_scope_question_still_escalates():
    result = classify("Can you tell me tomorrow's weather?", None)
    assert (result.outcome, result.reason) == ("escalate", "out_of_scope")
