# Evaluate SupportPilot

SupportPilot answers synthetic B2B support questions, shares a conversation across chat and voice, and records a simulated upgrade only after explicit confirmation. Allow about five minutes for the main flow.

## Open the demo

Use the HTTPS URL supplied with the final submission in desktop Chrome. Reviewer access is available during your approved window. Sign in to Cloudflare Access with the one-time code for your approved email address. Then enter the privately supplied **Reviewer access code** and select **Unlock demo**. Wait for **Connected** and **Event stream connected**. Workspace verification is a separate step below.

If an open page shows **Conversation unavailable** or **Access is temporarily unavailable**, reload Chrome and complete Cloudflare sign-in if prompted. If the app says the reviewer code was not accepted after a fresh sign-in, contact the operator through the approved private channel. Use the exact source tree linked in the final submission. The [offline setup](README.md#run-the-offline-demo) exercises chat, grounding and tools without a provider key.

## Try the main flow

| Step | Do this | Expect |
|---|---|---|
| Ground an answer | Ask “How many days do I have to request an invoice correction?” | A cited `SP-INVOICE` policy. The local M4 fixture uses **30 calendar days, r02**. The hosted runtime follows UTC: r02 through November 30, 2026, and **45 calendar days, r03** from December 1. Grounded answers may appear in one validated piece while progress streams separately. |
| Check scope | Before verifying, ask “What early termination fee applies under my verified contract?” Then ask “Can you tell me tomorrow’s weather?” | A request to verify or a support handoff for the private fee, and an escalation for out-of-scope weather. No private fee or weather forecast. |
| Watch tool execution | In **Synthetic workspace alias** and **Demo verification code**, enter your assigned hosted workspace alias and verification code, then select **Verify workspace**. Ask “Can I move to Enterprise, and what fee applies?” | Status updates for checking identity, subscription, agreement and applicable policy. A **$90.00** estimate with three citations, pending confirmation. Read order can vary in the provider planner profile. |
| Confirm and revisit | Say or type “Yes, please proceed” and check for an empty receipt list. If the quote expires, contact the operator before retrying. Select **Confirm simulated request** once, refresh in the same browser, then ask “What is my upgrade receipt?” | The chat message alone creates no receipt. The explicit click creates one simulated receipt, with the same ID after refresh and no real subscription change. |
| Inspect a trace | Expand **Turn diagnostics**, then select **Refresh diagnostics** if needed. | Turn profile, tool and stage timing, and available usage/estimated cost. A deterministic turn can show unavailable usage. A fresh browser context has its own history and diagnostics. |

Hosted reviewers each receive an unused synthetic fixture after that release candidate is deployed and verified. For local offline use, verify `pro-fee` with `DEMO-02-ONLY`. Each account allows one Enterprise receipt. Refresh in the same session to retrieve yours. Switching fixtures clears the prior workspace conversation.

| Alternate fixture | Public synthetic code | Expected result |
|---|---|---|
| `starter-flex` | `DEMO-01-ONLY` | Starter owner, eligible **$0.00** simulated quote if available. |
| `pro-missing` | `DEMO-05-ONLY` | Owner with missing agreement. The upgrade question escalates to contract support without a quote or receipt. |
| `pro-member` | `DEMO-08-ONLY` | Member. The upgrade flow requires a verified owner. |

## Exercise the live profiles

1. In your scheduled window, open desktop Chrome on the approved hostname. Your operator enables a two-turn streaming profile first. Ask for six fictional support titles with one sentence each and watch text arrive before the reply ends. For your second turn ask for another six and select **Cancel** after the first partial. Refresh and check that the cancelled turn has no final reply.
2. Wait for the operator to switch to grounded voice and tools. Verify your assigned workspace. Check the invoice correction citation and weather escalation in chat, then type “Remember my fictional chat reference is amber.”
3. Select **Start voice** once. Allow the site microphone and listen on the selected speakers. Ask the invoice correction question aloud. While its audio is still playing, say “What is my fictional chat reference?” Listen for the old reply to stop and for the new spoken answer “amber.” Look for waveform feedback, a partial transcript and one final turn per utterance.
4. Say “Remember my fictional voice reference is cobalt,” then “Can I move to Enterprise, and what fee applies?” Check the pending quote and its sources. Say “Yes” and check there is still no receipt. Stop voice and type “What is my fictional voice reference?” Check for “cobalt,” select **Confirm simulated request** once, and refresh to verify the same receipt. Use the same tab throughout the flow.
5. The window admits one voice connection up to 75 seconds and one provider-planned quote. If the microphone fails, the connection closes or the quote expires, preserve what you observed and contact the operator before retrying.
