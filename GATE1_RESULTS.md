# SupportPilot Gate 1 results

**Verdict: PASS for Gate 1.** Both clean Chrome contexts authenticated and demonstrated session isolation through Cloudflare. The deployed origin continued to enforce Access JWTs, the provider ledger remained `0|0|0`, and `pro-fee` stayed available. Gate 2 execution awaits separate authorization.

Validation date: November 29, 2026 (Central). Final production checks completed at 2:42 PM CST (20:42:39 UTC). Target: `https://supportpilot.kylebarnette.app`, OCI Chicago (`us-chicago-1`), Compose project `supportpilot-cloud`. Evidence applies to deployed Linux ARM64 app image `sha256:2347dbaa91cf1ee8daee34a3f333a74234bcef927be8defd811df7ed8fab404a`, tagged `supportpilot-cloud-app:b1afba8-accessjwt`. Its OCI revision label is `b1afba8ba12f463d01f1db1c0d87fcfba78377b3` and the image includes release patches. The documentation checkout is `78fc92c5a94162012e73419bd42ef41c85ec6b8a` with pre-existing local changes. The deployed image ID identifies the tested artifact.

## 1. Production session cookie

**PASS, live browser inspection.** In both Chrome contexts the actual production response set `__Host-supportpilot_session` with `Secure`, `HttpOnly`, `SameSite=Strict`, `Path=/`, `Max-Age=1800` and no `Domain` attribute. Chrome stored it against the exact hostname. Cookie values were compared in memory only and differed.

## 2. Second clean-profile isolation

**PASS, live clean-profile test.** Two empty, independent Chrome 158.0.8127.37 contexts each reached Cloudflare Access and completed the operator sign-in. Both got HTTP 401 with the app code omitted or invalid, issued no app cookie on denial, and enrolled with separate app cookies and empty history, active turn, quote and receipts. An authenticated wrong Origin returned HTTP 403.

## 3. History, state and receipts

**PASS, live edge and retained exact-image receipt evidence.** A and B both verified as the same synthetic `pro-rounding` workspace. A had a saved Enterprise turn, tool events and a pending confirmation. B had empty history, no active turn or confirmation, an empty receipt list, and no corresponding diagnostics or journal events while its SSE stream was open. B's direct cancellation of A's turn returned `cancelled:false`. B's accept and cancel requests for A's current quote and its replay of the existing `pro-rounding` confirmation each returned HTTP 404 with `confirmation_not_found`. B then created its own chat turn, which A could see in neither history nor diagnostics. Reloading A recovered its original history and quote.

The same deployed image's earlier private smoke logged two sessions, seven SSE turns, a replay-safe `pro-rounding` receipt, and recovery of the owner session and receipt in the persistence check. The original owner session and quote had expired by the public run, so receipt replay by the owner is retained private evidence. The live edge check used the still-existing database receipt and the same-workspace B snapshot as its foreign-receipt control. Production receipt counts stayed unchanged.

## 4. Authenticated Cloudflare streaming

**PASS, live Cloudflare SSE.** An authenticated Chrome stream returned HTTP 200 with `text/event-stream`, `Cache-Control: no-store`, a Cloudflare response marker and edge cache status `DYNAMIC`. The initial frame arrived at 164 ms, retrieval progress at 554 ms, and completion at 895 ms, measured from browser fetch. A read-only check confirmed the saved 30-calendar-day answer and r02 citation. The first browser run stopped on a harness assertion that expected “30 days” without “calendar.” The successful rerun verified both the answer and r02 in Chrome, observed unsupported-weather escalation, and received quote tool progress at 759 ms before completion at 1,254 ms. Four rerun streams received first frames in 82–126 ms. Unauthenticated public HTTPS requests to `/`, `/api/sessions`, `/api/events`, `/api/observability` and `/api/voice` returned HTTP 302 with successful TLS verification. NGINX's deployed API location has proxy buffering and caching off.

## 5. Deployed origin JWT enforcement

**PASS, live origin and connector checks.** A loopback HTTP probe inside the running app container used the canonical Host and Origin. `POST /api/sessions` without an assertion and with a malformed placeholder assertion returned HTTP 401 with `Access required.` in both cases. The configured issuer/audience pair was present. Public unauthenticated requests were redirected by Access. Running connector config revision 1 confirmed the exact route target and Host, Protect with Access required, and configured team/audience. NGINX forwards the JWT assertion and restricts ingress to the connector address. The HTTP middleware check above covers HTTP. The connector's Access gate covers the public WebSocket upgrade. A public upgrade without Access returned HTTP 302. Authenticated Chrome established WSS and received `Live voice is disabled.` without sending audio. Missing and malformed JWTs still returned 401 at the origin after the browser tests. [Cloudflare token validation](https://developers.cloudflare.com/tunnel/reference/origin-parameters/)

App and database reported healthy. Origin `/api/health` and `/api/ready` returned HTTP 200 with `ok` and `ready`. PostgreSQL reported pgvector 0.8.7. Published-port maps were empty for app, DB, proxy and connector. Deployed dependency versions were PyJWT 2.15.1, HTTPX 0.29.0 and websockets 16.1.1. The VM root filesystem had 39 GiB available.

## 6. Provider ledger and runtime

**PASS, live read-only.** Database queries before and after the browser checks returned `0|0|0` in voice, chat/planner and policy-seed order. Running settings were paid/chat/voice `0/0/0`, reservation cap `0`, RAG/tools `offline/offline`, and provider key absent.

## 7. Preserve pro-fee

**PASS, live read-only.** Existing synthetic receipts were one each for `starter-flex`, `pro-waived` and `pro-rounding`. `pro-fee` finished with zero receipt rows and zero quote rows. The external proof used `pro-rounding` and its existing synthetic receipt as a replay-denial control.

## 8. Final evidence and verification commands

- **Live external, unauthenticated:** `curl -sS --max-time 8 -o /dev/null -w 'status=%{http_code} tls=%{ssl_verify_result}\n' https://supportpilot.kylebarnette.app/<path>` for the five paths above.
- **Live origin, read-only:** strict-host-key SSH to the existing VM. `sudo docker inspect --format '{{.Name}} {{.Image}} {{json .HostConfig.PortBindings}}' supportpilot-cloud-{app,db,proxy,tunnel}-1`, and `sudo docker exec -i supportpilot-cloud-app-1 /app/.venv/bin/python -` with an HTTPX probe and sanitized environment/version checks. Connector configuration fields were filtered from the running connector log before display.
- **Live DB, read-only:** `sudo docker exec supportpilot-cloud-db-1 psql -X -At -U supportpilot_review -d supportpilot -v ON_ERROR_STOP=1` with `BEGIN READ ONLY`, ledger and receipt-count selects and `COMMIT`.
- **Manual/automated browser:** headed installed Chrome with Playwright 1.65.1 using two separate browser contexts and no persisted test profile or trace. No provider execution during Gate 1.
- **Retained private evidence:** see `private-smoke-accessjwt.log` and `private-smoke-accessjwt-persist.log` on the VM. The earlier encrypted restore and reboot are recorded in [CURSOR_ENGINEERING_HANDOFF.md](CURSOR_ENGINEERING_HANDOFF.md). This closure run did not repeat the restart or restore.

## Gate 2 execution plan

After deployment of the resource-limit correction, carry the approved OCI overlay in both baseline and live commands from [Gate C](HOSTED_ACCEPTANCE.md#gate-c--separately-authorized-hosted-live-provider-acceptance).

**Prepared only.** Start after Gate 1 PASS and separate explicit spending, scoped credential and operator-window authorization. The existing SupportPilot hostname, tunnel, OCI host, image, database and operator-only Access policy are the execution target. The deployed image reports Responses model `gpt-6-luna`, transcription model `gpt-live-transcribe` and a 75-second connection limit. Its planner calls the provider only at choices with more than one legal option. Verify these against the running image before activation. [Gate C runbook](HOSTED_ACCEPTANCE.md) · [GPT-6 Luna](https://developers.openai.com/api/docs/models/gpt-6-luna) · [Realtime transcription](https://developers.openai.com/api/docs/guides/realtime-transcription)

### Preflight and credential

1. Assign one operator to the Chrome walkthrough and one operator or a second terminal to shutdown. Record the approval, UTC start/end, image identity, Chrome version, speakers/mic route, baseline health, current Access protection, free disk, backup and tested restoration evidence. Confirm `0|0|0`, zero `pro-fee` receipts, and an empty live override before creating any key. Run an offline rehearsal of the prompts and verify the workstation microphone and speakers independently.
2. After approval, issue a short-lived restricted service-account key in a dedicated SupportPilot OpenAI project. Enable Responses inference for `gpt-6-luna` and Realtime transcription for `gpt-live-transcribe`. Restrict the project model allowlist to those two models and set the narrowest available key scopes and model/rate limits. OpenAI RBAC can group Responses and Realtime under model capability request permissions. Verify the effective scope in the project UI before using the key. Withhold organization administration, files, fine-tuning and other unrelated permissions. Enable an approved project spend alert and, if the provider UI accepts the approved amount, an enforced project hard limit as a second control. The app's 34-mill admission ceiling remains mandatory. If the approval requires a $0.034 invoice hard cap and the project cannot enforce that amount, hold execution and record the mismatch. [API keys](https://developers.openai.com/api/docs/guides/api-keys) · [RBAC](https://developers.openai.com/api/docs/guides/rbac) · [Spend limits](https://developers.openai.com/api/docs/guides/spend-limits)
3. Use the protected `live.yml` and mode-0600 `live.env` recipe in Gate C. Supply the key through silent input with shell tracing off. Keep it out of commands, terminal output, screenshots, browser storage, source control and general Docker inspection output. Use `live_dc config --quiet` and recreate only the app via `live_dc up -d --no-build --no-deps --force-recreate --wait app`. Validate effective modes, cap and key presence as a boolean, then verify authenticated readiness. Keep the same database volume and ledger.

### Phase A — Live chat and cancellation

Set `ACCEPT_MILLS=2`, `ACCEPT_CHAT=1`, `ACCEPT_VOICE=0`, with RAG and tools empty. Admit exactly two chat turns in one approved browser session.

1. Ask “Give me six fictional support ticket titles with a short explanation for each.” Observe at least two provider text deltas before completion, one saved assistant reply after reload and safe usage counts where available.
2. Ask for another six fictional titles. After a partial, use the turn's Cancel button. Require HTTP 200 and `cancelled:true`, terminal cancelled SSE, and no final assistant message for that turn after reload.
3. Require ledger `0|2|0`; record any race, fallback or incomplete coverage. Move to Phase B only if Phase A passed. Stop if either admission fails after reservation.

### Phase B — Grounded voice, interruption and continuity

Set cumulative `ACCEPT_MILLS=34`, `ACCEPT_CHAT=0`, `ACCEPT_VOICE=1`, `ACCEPT_RAG=offline`, `ACCEPT_TOOLS=provider`. Recreate and verify app as above. Remaining admission budget is 32 mills. One connection takes 30 and the two non-singleton planner choices take 1 each. Expect final ledger `1|4|0`. No second connection, embeddings, preflight inference call, planner re-run or cap increase.

1. On desktop Chrome with built-in speakers selected, verify `pro-fee` privately. In chat validate the invoice correction answer and currently effective policy citation, then ask the weather and require escalation. Type “Remember my fictional chat reference is amber.” Establish an empty receipt panel. Avoid an Enterprise prompt until the planned voice turn so both planner reservations remain available.
2. Start one voice connection with a 75-second stopwatch. Require external WSS HTTP 101, microphone waveform and partial caption followed by one final caption for each completed synthetic utterance. Say “How many days do I have to request an invoice correction?” Wait for audible speech. During playback say “What is my fictional chat reference?” Require the old audio to stop audibly, no stale playback, a separate Worklet render-stop observation and recovered spoken answer “amber.”
3. In the same connection say “Remember my fictional voice reference is cobalt.” Then say “Can I move to Enterprise, and what fee applies?” Require the live voice response and pending \$90.00 quote with three scoped citations, two provider selection events and six executed tool steps. Say “Yes” and verify zero receipts. If the connection window closes before required audio evidence, mark the run incomplete and preserve the spent reservations.
4. Stop voice. In the same browser session, ask in chat “What is my fictional voice reference?” Require “cobalt.” Verify captions, cited quote and shared history across modes. Select **Confirm simulated request** once, capture the synthetic receipt, reload and verify explicit replay returns the same receipt and PostgreSQL has exactly one `pro-fee` Enterprise receipt. Mark Gate 2 PASS only if the live checks and shutdown verification all pass.

### Observability and emergency shutdown

- During each phase record admitted requests and ledger checkpoints, UTC timestamps, safe correlation/turn IDs, outcome categories, Cloudflare HTTP/SSE/WSS statuses, time to first delta, transcript/agent/playback durations, provider token/usage fields when reported, and Worklet render-stop milliseconds separately from the physical observation. Track HTTP 429/503 and app readiness. Keep saved evidence free of cookie values, codes, keys, audio and raw provider payloads.
- Reconcile the app counter `30 × voice + chat/planner + policy seed` with the 34-mill ceiling. Keep provider-reported billable usage and estimated cost alongside the reservation ledger. At \$0.017/minute, 75 seconds of transcription is about \$0.02125 plus text and planner charges at the published rate. Playback synthesis runs locally. Provider billing may arrive later. [Transcription pricing](https://developers.openai.com/api/docs/models/gpt-live-transcribe) · [Responses pricing](https://developers.openai.com/api/docs/models/gpt-6-luna)
- On unexpected admission, missing isolation/JWT protection, wrong profile, quota/access failure, ledger drift or loss of oversight, stop the browser turn and voice immediately. In the prepared VM shell run `dc --profile edge stop tunnel` and `dc stop app` to terminate ingress and in-flight provider work. Revoke the dedicated key immediately through the authorized project operator. Keep PostgreSQL and its data volume intact.
- On normal completion, or after emergency containment, recreate the baseline app with `dc up -d --no-build --no-deps --force-recreate --wait app` using `review.env` and the approved baseline Compose file set, including the resource overlay after correction. Revoke the dedicated key and remove its temporary file. Verify key absent, paid/live flags and cap zero, offline RAG/tools, ready app and the retained final ledger and receipt count. After an emergency, keep the connector stopped pending disposition. Never reset the ledger to regain admissions.
