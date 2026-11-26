# Product specification

SupportPilot helps a reviewer get grounded answers and request an Enterprise upgrade for a fictional B2B SaaS account. Chat and voice share a transcript, verified account, action confirmation, and receipt. Reviewers see live progress, citations, a microphone waveform, and an expandable trace drawer.

## Synthetic domain and workflows

Seed Starter, Professional, and Enterprise accounts. Cover an eligible upgrade, an early termination fee, an already-Enterprise account, failed verification, and an unavailable contract check. All policies, account identifiers, verification challenges, contracts, and actions are synthetic.

- A support question returns tier-appropriate cited policy or escalates.
- An upgrade verifies identity, obtains subscription and contract, retrieves applicable policy, determines eligibility, requests explicit confirmation, and records one simulated action.
- A reviewer can switch between chat and voice, interrupt playback with speech, reconnect, and resume the same session.
- Controlled failures produce a visible error and a recoverable next step.

## Operational requirements

Keep sessions isolated, use bounded provider calls, apply public rate and payload limits, and keep credentials server-side. Support desktop Chrome as the tested voice path and record Safari compatibility. Provide useful progress during provider calls. Treat unsupported requests and conflicting evidence as escalation.

Limit scope to English-language review flows with one active turn per session. Exclude real billing, CRM, payments, SSO, custom training, Kubernetes, multi-agent infrastructure, and additional admin interfaces.
