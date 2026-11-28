# Railway operator handoff

**Staging is on hold pending Railway login, target confirmation and infrastructure approval.** Follow the [controlled staging gate](STAGING_GATE_AND_HOSTED_ACCEPTANCE.md) and the [independent disposition](FINAL_SECURITY_DISPOSITION.md). The source candidate for review is `b1afba8ba12f463d01f1db1c0d87fcfba78377b3`. The existing `.railway/railway.ts` passes SDK 3.19.0 typechecking and declares a one-replica app, a private one-replica PostgreSQL 17/pgvector service, a 512 MB volume and `/api/ready` health checking. The checked-in configuration starts with zero provider spend. [Deployment baseline](../../DEPLOYMENT.md) · [Railway IaC](https://docs.railway.com/infrastructure-as-code/reference)

## Before obtaining approval

Sign in to the existing Railway account with the pinned CLI, then identify the exact workspace, project and staging environment and verify the subscription and usage. Obtain operator approval for the target and spend window. Record the approved host, reviewer-access plan, hosting exposure window and compute allowance. Paid reviewer functionality needs separate approval using an explicit limit. Remaining local suite reservations cannot be transferred to a new Railway ledger.

## After explicit approval

1. In a checkout of the private repository, verify the source ref and create a clean upload tree. Use only the selected target. Keep shell tracing disabled during configuration.

   ```sh
   reviewed_sha=b1afba8ba12f463d01f1db1c0d87fcfba78377b3
   git fetch origin codex/live-planner-closure
   test "$(git rev-parse FETCH_HEAD)" = "$reviewed_sha" || exit 1
   upload_dir="$(mktemp -d)"
   git archive "$reviewed_sha" | tar -x -C "$upload_dir"
   cd "$upload_dir"
   test ! -e .env || exit 1
   npm install --no-save --package-lock=false --ignore-scripts railway@3.19.0
   rail() { npx --yes --package=@railway/cli@5.76.2 -- railway "$@"; }
   rail --version
   # Define RAILWAY_PROJECT_ID and RAILWAY_ENVIRONMENT_ID for the approved target.
   rail link --project "${RAILWAY_PROJECT_ID:?Set approved project ID}" \
     --environment "${RAILWAY_ENVIRONMENT_ID:?Set approved environment ID}"
   rail status
   ```

2. In the approved environment's shared variables, supply `POSTGRES_PASSWORD`, `SUPPORTPILOT_DATABASE_URL`, `SUPPORTPILOT_REVIEWER_CODE` and `SUPPORTPILOT_ORIGIN`. Enter secrets in Railway's variable UI. Use a URL-safe generated database password. The app connection form is `postgresql://supportpilot:<password>@postgres.railway.internal:5432/supportpilot`. Use a high-entropy 32–128 character URL-safe reviewer code. Set the exact approved HTTPS origin if already known. A temporary `https://supportpilot-bootstrap.invalid` origin keeps browser admission closed until the real host is available. Disable auto-deploy for the app. Confirm the candidate database volume is empty or independently reviewed for compatibility and retained data.

   ```sh
   rail config plan --environment "$RAILWAY_ENVIRONMENT_ID"
   # Check target, service identities, private DB, retained volume, and zero-spend defaults.
   # Apply only the approved plan. Stop on unexpected deletion or exposed database networking.
   rail config apply --environment "$RAILWAY_ENVIRONMENT_ID"
   rail up --service postgres --environment "$RAILWAY_ENVIRONMENT_ID" --detach
   rail deployment list --service postgres --environment "$RAILWAY_ENVIRONMENT_ID"
   ```

3. Upload the app privately with the temporary origin and paid providers disabled. Keep PostgreSQL on private DNS. Configure the approved restricted edge before attaching the reviewer host. Block direct origin access, verify per-source rate and simultaneous connection limits, then set `SUPPORTPILOT_ORIGIN` to the exact approved `https://` origin. Verify Dockerfile selection in the build records and record both resulting image digests.

   ```sh
   rail up --service app --environment "$RAILWAY_ENVIRONMENT_ID" --detach
   rail deployment list --service app --environment "$RAILWAY_ENVIRONMENT_ID"
   # Set APP_ORIGIN to the approved canonical HTTPS origin.
   curl -fsS "${APP_ORIGIN:?Set approved app origin}/api/health"
   curl -fsS "$APP_ORIGIN/api/ready"
   ```

   Confirm both return 200, health reports `ok`, readiness reports `ready`, and TLS is trusted. Expected startup applies migration checksums under the database advisory lock and seeds approved offline vectors. Check the actual image digests against the independent review and rescan as needed before sharing the URL. [CLI link](https://docs.railway.com/cli/link) · [CLI upload](https://docs.railway.com/cli/up) · [Domain setup](https://docs.railway.com/networking/domains/working-with-domains)

4. From a clean desktop Chrome profile, verify denied admission without the code, successful private admission, a host-only Secure/HttpOnly cookie, denied cross-origin mutations, quoted and cited r02 invoice policy, and an unverified private-fee refusal. Confirm two isolated sessions, SSE progress and successful ordinary reconnect. The default offline host supports a synthetic quote and explicit approval.

5. If separately approved for providers, set these app variables in the approved environment. Record effective values with secret values omitted.

   | Variable | Approved reviewer setting |
   |---|---|
   | `SUPPORTPILOT_RAG_MODE` | `offline`. Reviewer policy retrieval uses pgvector and the approved synthetic catalog. |
   | `SUPPORTPILOT_TOOLS` | `provider`. A full quote uses two planner reservations. |
   | `SUPPORTPILOT_LIVE_VOICE` | `1` for approved live transcription. |
   | `SUPPORTPILOT_LIVE_CHAT` | `0` in this reviewer profile. Use accepted live chat evidence or the separately approved chat streaming profile for model deltas. |
   | `SUPPORTPILOT_ALLOW_PAID` | `1` only during the approved window. |
   | `SUPPORTPILOT_RESERVATION_LIMIT_MILLS` | Exact separately approved limit. One successful voice connection plus one quote reserves 32 mills. The existing local suite has only six mills remaining. |
   | `OPENAI_API_KEY` | Server-only secret for GPT-6 Luna Responses and Realtime transcription. |

   Keep activation separate from the IaC bootstrap and re-review before any subsequent plan apply. Record the ledger before and after. For the final smoke, use a fresh synthetic account and record waveform, partial/final captions, audible speaker interruption, recovery and cross-modal recall. Then use a voice turn to quote, show live steps, confirm explicitly once and verify the same receipt after refresh. Reserve `pro-fee` for the Loom where practical. Record provider-reported usage when present and label estimates and unavailable data. Do not repeat the accepted two-case planner check just to re-prove order variation.

## Hold or recover

Pause if the source SHA, hosting identity, TLS, private DNS, schema checks, budget or reviewed image identity differs. To disable paid use, revert tools to `offline`, turn voice and live chat off, set paid opt-in and the reservation cap to zero, and remove the runtime provider key when operationally approved. Restore only a reviewed app build compatible with the retained database. Preserve the volume and reservation ledger. For an incompatible migration, review a forward fix. A first deployment may require removing the app's public domain and stopping the app after authorization while preserving PostgreSQL.
