# Submission package

**NO-GO for submission and final live recording.** Operator-only [SupportPilot HTTPS](https://supportpilot.kylebarnette.app/) runs the recovery app at `a671e6b` with zero provider allowance. Keep the rehearsal separate from final footage. Authenticated browser smoke, the authorized Gate 2 live capture, independent reviewer access, and Loom playback remain open. Loopp asks for the repository, hosted demo and a 5–8 minute Loom.

## Submission checklist

- [ ] Pin the approved source SHA and verify it matches the deployed image and recorded footage.
- [ ] Record digest-specific acceptance for any approved recovery image. Verify the zero-spend production baseline and then run the separately authorized Gate 2 walkthrough. [Deployment and rollback](DEPLOYMENT.md#production-recovery)
- [ ] Approve reviewer access and timing, then independently verify repository access, hosted chat/voice/action flows and Loom playback from the intended access contexts.
- [ ] Replace all placeholders in the draft, including the reviewer guide. Confirm the approved sharing settings and exact link destinations.
- [ ] Obtain explicit publication and send authorization. Reply to the original Loopp thread and retain the sent-message record.

## Verify the three links independently

Use a fresh Chrome profile with only an approved reviewer identity. Use an external network and no existing operator authentication. Record check date, expected result, actual result, runtime SHA and permitted audience. Keep admission material out of screenshots and traces.

| Link | Acceptance check | Placeholder |
|---|---|---|
| GitHub | Open the pinned source tree, README and placeholder-only `.env.example`. Verify the approved reviewer can read all three. Clone or reproduce read access from the reviewer account. Confirm the reviewer guide is also accessible if shared from a separate documentation ref. That ref documents the release, and the pinned runtime tree remains the build target. | `<VERIFIED_GITHUB_URL>` |
| Live demo | Open trusted HTTPS. Complete the authorized access and app admission flows in a clean profile. Verify chat and citations, approved tool and voice scope, microphone permission and SSE/WSS. Exercise the actual reviewer budget and fixture path, including an available receipt scenario where intended. Check access instructions are usable without the operator’s account. | `<VERIFIED_LIVE_DEMO_URL>` |
| Loom | Play the recording start to finish as the approved viewer. Verify duration, audible speech and interruption, screen and webcam, all requested behaviors and the intended access scope. Check for secret leakage and confirm disclosed profiles match the recording. | `<VERIFIED_LOOM_URL>` |

Assign each reviewer an unused synthetic workspace after the release candidate passes the hosted tests. Confirm the reviewer schedule and budget with the operator. Share private access codes through the approved channel. Use the [reviewer guide](REVIEWER_GUIDE.md), [hosted gates](HOSTED_ACCEPTANCE.md) and [recording script](DEMO_SCRIPT.md) to verify the final materials before replacing placeholders.

## Draft reply

**Subject** — Re: Next Steps: AI Engineer Technical Assessment

Hello Loopp team,

Thanks for the opportunity. Here is SupportPilot, my full-stack customer support agent assessment.

- GitHub repository — <VERIFIED_GITHUB_URL>
- Live demo — <VERIFIED_LIVE_DEMO_URL>
- Loom walkthrough — <VERIFIED_LOOM_URL>

The walkthrough shows streaming chat, cited policy answers, live voice interruption, and a simulated subscription upgrade that requires explicit confirmation. The README covers local setup, chunking, architecture and trade-offs.

Please use the email address and access window arranged separately. The reviewer guide walks through the timed live chat and voice profiles. <VERIFIED_REVIEWER_GUIDE_URL>

Best,

Kyle
