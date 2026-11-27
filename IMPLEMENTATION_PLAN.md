# Implementation plan

Budget is 24 focused hours. Target submission by December 1, 2026, ahead of the expected December 2 deadline. The exact cutoff is open. Keep milestones open until the evidence in the traceability matrix satisfies their gates.

| Milestone | Hours | Acceptance gate |
|---|---:|---|
| M0 Review | 1.5 | Reconcile requirements, review architecture, and record decisions and assumptions. |
| M1 Foundation and voice spike | 4.0 | Passed. The owner confirmed the physical Chrome gate on `3c78bcd`; independent review and hosted CI passed. Merged and verified on `1aabcf1`. |
| M2 Chat and state | 2.5 | Canonical session persists, streams, resumes, and preserves isolation. |
| M3 Retrieval | 2.5 | Dependent implementation and offline evaluation complete. Reconcile with verified main after M2 acceptance. Live semantic recall and grounding gates remain open. |
| M4 Tools | 3.0 | Offline planner, shared grounding and simulated upgrades implemented on a dependent branch. Provider-directed selection and physical demo acceptance remain open. See [M4 evidence](M4_EVIDENCE.md). |
| M5 Integrated voice | 3.5 | Shared agent, interruption, timing and canonical state verified offline. Physical and live checks remain open. See [M5 evidence](M5_EVIDENCE.md). |
| M6 Observability, resilience, and security | 2.5 | Redacted diagnostics, provider usage and bounded recovery implemented and verified offline. Live evidence and independent security review remain open. See [M6 evidence](M6_EVIDENCE.md). |
| M7 Deployment | 2.5 | Offline release profile, audit and local HTTPS rehearsal. Authorized deployment and public smoke remain open. |
| M8 Submission | 2.0 | Candidate README, assessment crosswalk, Loom storyboard and submission checklist prepared. Recording, verified links and authorization remain open. |

Critical path runs through authorized provider access, real voice feasibility, shared turn contract, retrieval and tools, cross-modal integration, public smoke, then recording. Revisit the voice transport after the M1 spike if barge-in or capture misses. Start authorized hosting validation by November 30 if available. Cut polish, corpus breadth beyond meaningful evaluation, and extra browser targets first. Preserve all assessment requirements.

Git workflow uses a stable `main`, one milestone branch, conventional commits, and PRs with scoped evidence. Hosted CI is deterministic. Live provider, production, and hardware checks have separate evidence. Do not merge or deploy without explicit authorization.
