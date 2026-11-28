# SupportPilot release gate — November 27, 2026

The release candidate is `b1afba8ba12f463d01f1db1c0d87fcfba78377b3`, tree `bb63bad1c8cbc836a0824f3ca8bc43d28eafe018`. [Draft PR #4](https://github.com/KTBarnette/SupportPilot/pull/4) remains open. Its five [hosted CI jobs](https://github.com/KTBarnette/SupportPilot/actions/runs/46094897763) passed, and the CI checkout matched the candidate tree. These handoff documentation changes sit on a separate branch. The acceptance evidence below remains attributed to the tested commits.

## Completed evidence

| Tested commit | Evidence |
| --- | --- |
| `bbf468c` | Independent offline README setup, recorded offline O1–O6 observations, durable synthetic receipt, live streamed chat, AirPods interruption and voice-to-chat recall, and the live embedding canary. Offline O3 in-flight progress was captured by hosted Chromium. The embedding run verified one canary. |
| `bbf468c` | After-partial live cancellation verified HTTP 200, terminal SSE, zero saved assistant reply and absence after reload. The original response body was unavailable. The exact `cancelled:true` response has deterministic coverage. |
| `b1afba8` | 62 backend tests, 25 browser checks across the offline matrix, milestone evaluators, lint, typecheck, builds, and the five hosted CI jobs. |
| `b1afba8` | Both live planner orders produced a $90.00 quote with three citations and observable progress. The two cases used four provider selections with reported usage. The owner cancelled both quotes, a separate session could not cancel either, and no receipt was created. The cumulative suite reserved 104 of 110 mills. This is application admission accounting. |
| `b1afba8` | Local Linux ARM64 and AMD64 build logs exist for both images. The separate local ARM64 scan records layer and runtime findings. A target platform build and its exact digest still need independent disposition for Railway. |

The local transfer package holds the raw evidence and database snapshots with session identifiers replaced. Keep the original evidence and database volumes available on the Mac Studio.

## Resume with independent review

1. Review [the image audit](SECURITY_AUDIT.md#final-delivery-image-review) and the transferred release review packet. Record the independent reviewer, date, exact intended Railway app and PostgreSQL image digests, platform, and findings disposition. The ARM64 database runtime scan reported zero critical or high findings. The app runtime retained one critical classification and 39 high rows. Base the decision on the exact target artifacts and vendor/package applicability.
2. Review [the Railway preparation](DEPLOYMENT.md#railway-configuration-and-preflight), including private PostgreSQL, no DB TCP proxy, preserved volume, one replica per service, the approved canonical HTTPS origin, and zero-spend bootstrap. Record independent sign-off and obtain separate deployment and hosting approval.
3. After that approval, follow the [hosted acceptance procedure](DEPLOYMENT.md#reviewer-profile-and-public-acceptance) against the actual HTTPS URL. Verify health, readiness, admission and cookie scope, SSE, WSS, citation, and a single explicitly confirmed synthetic receipt after refresh. Record the tested deployment SHA and image digests.
4. Track the still-open hardware and live assertions in [manual acceptance](MANUAL_ACCEPTANCE.md). Speaker-specific interruption, the full live voice-to-quote-to-confirmation chain, exact live cancellation response JSON, and live verification of the corrected transcription and embedding usage fields remain open. Use existing evidence for completed cases and obtain separate authorization for new provider requests.
5. Finish the [recording and submission checklist](SUBMISSION.md) after hosted acceptance. The repository access check, HTTPS demo link, Loom link, and send approval are pending.
