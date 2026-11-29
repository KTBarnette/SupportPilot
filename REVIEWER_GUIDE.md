# Evaluate SupportPilot

SupportPilot answers synthetic B2B support questions, shares a conversation across chat and voice, and records a simulated upgrade only after explicit confirmation. Allow about five minutes for the main flow.

## Open the demo

Use the HTTPS URL supplied with the final submission in desktop Chrome. Hosted access is pending acceptance. Where required, sign in with the approved review email, then enter the privately supplied **Reviewer access code** and select **Unlock demo**. This code is separate from the public synthetic fixture codes below. The [offline setup](README.md#run-the-offline-demo) works without a provider key and exercises chat, grounding and tools. For source inspection, use the [pinned runtime tree](https://github.com/KTBarnette/SupportPilot/tree/b1afba8ba12f463d01f1db1c0d87fcfba78377b3).

## Try the main flow

| Step | Do this | Expect |
|---|---|---|
| Ground an answer | Ask “How many days do I have to request an invoice correction?” | A cited `SP-INVOICE` policy. The local M4 fixture uses **30 calendar days, r02**. The hosted runtime follows UTC: r02 through November 30, 2026, and **45 calendar days, r03** from December 1. Grounded answers may appear in one validated piece while progress streams separately. |
| Check scope | Before verifying, ask “What early termination fee applies under my verified contract?” Then ask “Can you tell me tomorrow’s weather?” | A request to verify or a support handoff for the private fee, and an escalation for out-of-scope weather. No private fee or weather forecast. |
| Watch tool execution | In **Synthetic workspace alias** and **Demo verification code**, enter `pro-fee` and `DEMO-02-ONLY`, then select **Verify workspace**. Ask “Can I move to Enterprise, and what fee applies?” | Status updates for checking identity, subscription, agreement and applicable policy. A **$90.00** estimate with three citations, pending confirmation. Read order can vary in the provider planner profile. |
| Confirm and revisit | Say or type “Yes, please proceed” and check for an empty receipt list. If the quote is no longer visible, ask for it again. Select **Confirm simulated request** once, refresh in the same browser, then ask “What is my upgrade receipt?” | The chat message alone creates no receipt. The explicit click creates one simulated receipt, with the same ID after refresh and no real subscription change. |
| Inspect a trace | Expand **Turn diagnostics**, then select **Refresh diagnostics** if needed. | Turn profile, tool and stage timing, and available usage/estimated cost. A deterministic turn can show unavailable usage. A fresh browser context has its own history and diagnostics. |

A confirmed account/target request can occupy that fixture across sessions. If `pro-fee` is already used, try the agreed alternate or review the quoted workflow without confirming twice. A separate browser cannot retrieve another session’s receipt. Switch fixtures after the voice and receipt checks because switching clears the prior workspace’s conversation.

| Alternate fixture | Public synthetic code | Expected result |
|---|---|---|
| `starter-flex` | `DEMO-01-ONLY` | Starter owner, eligible **$0.00** simulated quote if available. |
| `pro-missing` | `DEMO-05-ONLY` | Owner with missing agreement. The upgrade question escalates to contract support without a quote or receipt. |
| `pro-member` | `DEMO-08-ONLY` | Member. The upgrade flow requires a verified owner. |

## Try voice and interruption

In the same verified browser session, type “Remember my fictional reference is amber.” If the hosted reviewer profile has voice enabled, select **Start voice** and allow the site microphone. Say “What is my fictional reference?” Look for waveform feedback and a partial transcript that resolves into one final turn. Listen for “amber.”

Ask “What early termination fee applies under my verified contract?” As the audio reply plays, say “Remember my fictional reference is cobalt.” The old audio should stop, and the new turn should complete. Select **Stop voice** and type “What is my fictional reference?” The chat should recall “cobalt.” Use the same browser tab to preserve the session. A voice connection is capped at 75 seconds. If the control is unavailable, use the chat flow and the verified Loom voice segment once published. The local offline profile cannot prove real microphone interruption.
