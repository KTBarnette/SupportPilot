# SupportPilot release gate — November 27, 2026

The release candidate is `b1afba8ba12f463d01f1db1c0d87fcfba78377b3`, tree `bb63bad1c8cbc836a0824f3ca8bc43d28eafe018`. [Draft PR #4](https://github.com/KTBarnette/SupportPilot/pull/4) remains open. Its five [hosted CI jobs](https://github.com/KTBarnette/SupportPilot/actions/runs/46094897763) passed, and the CI checkout matched the candidate tree. These handoff documentation changes sit on a separate branch. The acceptance evidence below remains attributed to the tested commits.

## Completed evidence

| Tested commit | Evidence |
| --- | --- |
| `bbf468c` | Independent offline README setup, recorded offline O1–O6 observations, durable synthetic receipt, live streamed chat, AirPods interruption and voice-to-chat recall, and the live embedding canary. Offline O3 in-flight progress was captured by hosted Chromium. The embedding run verified one canary. |
| `bbf468c` | After-partial live cancellation verified HTTP 200, terminal SSE, zero saved assistant reply and absence after reload. The original response body was unavailable. The exact `cancelled:true` response has deterministic coverage. |
| `b1afba8` | 62 backend tests, 25 browser checks across the offline matrix, milestone evaluators, lint, typecheck, builds, and the five hosted CI jobs. |
| `b1afba8` | Both live planner orders produced a $90.00 quote with three citations and observable progress. The two cases used four provider selections with reported usage. The owner cancelled both quotes, a separate session could not cancel either, and no receipt was created. The cloned retest database showed a voice/chat/seed ledger of `0|4|0`. The cumulative suite reserved 104 of 110 mills. This is application admission accounting. |
| `b1afba8` | Both images built for Linux ARM64 and AMD64. Local production-profile HTTPS passed both release Chromium cases with a zero ledger. Railway IaC typechecked with SDK 3.19.0. The later runtime scans covered both platforms. |

The local transfer package holds the raw evidence and database snapshots with session identifiers replaced. Keep the original evidence and database volumes available on the Mac Studio.

## Current gate

**Independent security disposition: CONDITIONAL GO** for a time-limited, reviewer-gated synthetic assessment. Both app architectures have 38 high rows across 11 CVEs. The reviewer found the MiniZip critical label inapplicable to the inspected images. Both PostgreSQL scans reported zero findings. Review the actual deployed artifacts and controls before opening reviewer access. [Final security disposition](docs/release-review/FINAL_SECURITY_DISPOSITION.md)

**Railway staging: NO-GO pending authentication, target confirmation, and infrastructure authorization.** Sign in to the existing Railway account with the pinned CLI, then confirm the workspace, project, staging environment, plan, and approved spend window. The proposal is up to $1 of incremental infrastructure usage for 24 hours on an existing suitable plan. [Staging gate and hosted acceptance](docs/release-review/STAGING_GATE_AND_HOSTED_ACCEPTANCE.md)

1. After approval, review the exact staging plan and use the reviewed runtime SHA. Preserve the private PostgreSQL volume, require private DNS and no database TCP proxy, and start with paid providers disabled and the reservation cap at zero. [Railway operator runbook](docs/release-review/RAILWAY_OPERATOR.md)
2. Verify the actual deployed app and database digests, app UID and privileges, and controlled HTTPS ingress. Prove the direct origin is blocked, enforce per-source rate and concurrent connection limits, and verify reviewer admission and session isolation before granting access. Hold if any mandatory control cannot be verified.
3. Carry forward the exact-candidate CI, local HTTPS rehearsal, Railway IaC typecheck, and both corrected planner cases. Use the hosted pass to address the remaining physical and integration evidence. The exact live cancellation response and corrected live transcription and embedding usage remain open. Hosted provider activation requires separate approval, with a proposed 32-mill reservation cap for one voice connection and one planner quote.
4. Finish the recording and submission checklist once hosted acceptance and reviewer access are approved. [Loom and submission](docs/release-review/LOOM_AND_SUBMISSION.md)

## Docker recovery verification

The Mac Studio engine responded after the virtualization crash. All 17 named volumes were present. Sixteen reported clean PostgreSQL 17 shutdown and one was empty, consistent with the prior inventory. A temporary copy of each key database verified the offline receipt count of one and the corrected planner ledger of `0|4|0`. The encrypted transfer image, its 208 payload entries, and both sets of scan report checksums passed verification. The image retains the original handoff instructions. Use this gate and the updated operator documents for the later decision.

The two stopped offline-desktop containers lack their original backing images, and the four reviewed image IDs are absent from the active Docker store. The four reviewed runtime filesystem archives remain readable. Keep the stopped containers and original volumes for evidence, and verify the actual Railway images against the final disposition.
