"""Canonical routing shared by chat and finalized voice turns."""

import re
from dataclasses import dataclass

from .observability import note
from .rag import service as rag
from .tools import executor as tools

REFERENCE = r"(?:chat |voice )?reference(?: color)?"
REMEMBER = re.compile(
    rf"remember (?:that )?my fictional {REFERENCE} is ([a-z-]{{1,32}})[.!?]?",
    re.IGNORECASE,
)
RECALL = re.compile(rf"what (?:is|was) my fictional {REFERENCE}[.!?]?", re.IGNORECASE)


@dataclass(frozen=True)
class Reply:
    text: str = ""
    cancelled: bool = False
    policy: rag.Result | None = None
    upgrade: dict | None = None

    async def publish(self, store, token, turn_id):
        return await store.finish(
            token,
            turn_id,
            "completed",
            self.text,
            **({"policy": self.policy} if self.policy else {}),
            **({"upgrade": self.upgrade} if self.upgrade else {}),
        )


async def reply(token, turn_id, messages, key):
    await note(
        token,
        turn_id,
        "prompt_profile",
        {
            "profile": "grounded_support_v1" if rag.mode() else "canonical_support_v1",
            "context_messages": len(messages),
        },
    )
    question = messages[-1]["content"].strip() if messages else ""
    if rag.mode():
        if REMEMBER.fullmatch(question):
            return Reply(
                "I’ll remember that fictional reference for this conversation."
            )
        if RECALL.fullmatch(question):
            for message in reversed(messages[:-1]):
                match = REMEMBER.fullmatch(message["content"].strip())
                if message["role"] == "user" and match:
                    return Reply(f"Your fictional reference is {match[1].lower()}.")
            return Reply("There’s no fictional reference in the recent conversation.")
    action = await tools.reply(token, turn_id, messages, key=key)
    if action is not None:
        return Reply(action.text, action.cancelled, upgrade=action.proposal)
    policy = await rag.policy_reply(token, turn_id, messages, key)
    if policy is not None:
        return Reply(policy.text, policy.route == "cancelled", policy=policy)
    return None
