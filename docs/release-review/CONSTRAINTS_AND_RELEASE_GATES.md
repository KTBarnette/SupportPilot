# Constraints and release gates

| Authority | Requirements |
|---|---|
| Loopp | A working hosted dual-mode support agent, full source and README, a 5–8 minute screen-and-webcam Loom, and a reply with all three links within seven days. The assignment sets no specific AI provider, host or API budget. [Original and follow-up](https://mail.google.com/mail/u/0/#all/1a213c7915447185) |
| Independent review | Bind exact running images to the disposition, reassess drift, prove app UID and restrictions, keep a dedicated private synthetic DB, test rate and connection bounds and admission over trusted HTTPS, verify scoped diagnostics and secret containment, and enforce provider and shutdown limits. These are binding for hosted reviewer operation. [Disposition](FINAL_SECURITY_DISPOSITION.md) |
| Operator | Studio primary, MacBook Pro fallback, zero incremental hosting charges for the selected local path, separate approval for Cloudflare changes, reviewer access, paid key or budget, Loom sharing, and submission. Railway existing-credits authorization was target-specific and capped at $1 for 24 hours. The Studio session needs its own deployment and publishing approval. |
| Optional production hardening | Split migration/runtime DB roles, individual in-app revocation, signed build provenance, distributed quotas, and tighter retention controls before broader use. |

## Gate order

1. **Source and target.** Verify clean exact runtime, new handoff SHA, approved host, private stack, Cloudflare ownership, availability and cost ceiling.
2. **Local runtime.** Inspect actual image identities, approve scan differences, verify UID 10001, no added capabilities, no usable elevated mount helpers, no new privileges or sensitive mounts, private DB, canonical origin and zero provider settings. Stop on mismatch.
3. **Operator-only HTTPS.** Obtain explicit approval to create the named tunnel and publish DNS. Configure narrowly scoped Access before any route. Verify no bypass. Prove both ingress controls, health and readiness, scoped cookies and sessions, cache bypass and sanitized outputs. Reviewer access stays closed.
4. **Physical voice and WSS.** Operator approval is required for the separate 32-mill reservation. Verify actual hosted voice before calling the technical assessment complete. Preserve earlier planner results.
5. **Release.** Approve reviewer identities, GitHub access, hosting window and a separate provider allowance or explicit chat-only agreement with Loopp. Check the intended reviewer can access all three links. Ask for authorization before sharing the Loom or submitting.
6. **Close.** Stop connector to cut access, disable any separately enabled paid providers, retain the volume and evidence, and close or remove the approved route when authorized.

Never add a public DB route or unrestricted demo. A failed security check is a release stop, even when the application is running. No unrelated environment changes, merges, or runtime modifications are part of this handoff.
