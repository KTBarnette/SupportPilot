# SupportPilot deployment and rollback

The release branch ships an offline-first reviewer profile. Railway provisioning, custom domain activation, paid features and deployment require separate authorization and recorded costs.

## Local production rehearsal

Run from the release candidate in a clean checkout. This test uses the real production profile, passwords in the disposable fixture, self-signed loopback HTTPS, and deterministic response/transcription paths. The temporary certificates are ignored and excluded from the image.

```sh
(cd apps/web && npm ci && npx playwright install chromium)
scripts/m7-local-tls.sh
docker compose --env-file /dev/null -p supportpilot-m7-test -f compose.yml -f compose.m7-test.yml up --build --wait --wait-timeout 100
(cd apps/web && SUPPORTPILOT_BASE_URL=https://localhost:23765 npm run test:e2e -- release.spec.ts)
python3 scripts/m7-recover.py
docker compose --env-file /dev/null -p supportpilot-m7-test -f compose.yml -f compose.m7-test.yml exec -T -e SUPPORTPILOT_RESERVATION_LIMIT_MILLS=31 app /app/.venv/bin/python m7_budget.py
docker compose --env-file /dev/null -p supportpilot-m7-test -f compose.yml -f compose.m7-test.yml down -v
```

Run against a fresh disposable test volume because upgrade receipts and reservations deliberately persist. The last command applies only to that named test project. Preserve the retained development database. The app uses a production Secure cookie and the loopback-only test override accepts its temporary certificate.

## Railway configuration and preflight

The TypeScript IaC defines one app, one private PostgreSQL 17 service with pgvector and one persistent volume. It leaves both service sources unset for an explicit reviewed upload and declares no public domain or database TCP proxy. The current Railway guide uses `.railway/railway.ts`. Its legacy config-as-code format is unavailable for new services. [Railway IaC reference](https://docs.railway.com/infrastructure-as-code/reference) · [Private networking](https://docs.railway.com/networking/private-networking)

| Setting | Value or handling |
|---|---|
| `SUPPORTPILOT_ENV` | `production`. Railway startup rejects an unrecognized or development profile. |
| `SUPPORTPILOT_ORIGIN` | One approved canonical HTTPS origin, without a path or trailing slash. Set the shared value to the actual approved host when available. |
| `SUPPORTPILOT_REVIEWER_CODE` | Secret 32–128 URL-safe characters. Enter through the environment secret controls. Provide to authorized reviewers privately. |
| Shared `POSTGRES_PASSWORD` and `SUPPORTPILOT_DATABASE_URL` | Use a generated URL-safe password and a URI pointing to the same-environment `postgres.railway.internal`, database and role `supportpilot`. The app’s `DATABASE_URL` resolves from that shared secret. The pinned image includes the extension binaries. Leave database public access disabled. |
| `PORT` | Railway supplies the container port. Its local default is 8080. TLS terminates at the trusted edge. |
| Model controls | IaC defaults to `SUPPORTPILOT_RAG_MODE=offline`, `SUPPORTPILOT_TOOLS=offline`, `SUPPORTPILOT_ALLOW_PAID=0` and `SUPPORTPILOT_RESERVATION_LIMIT_MILLS=0`. See README for live switches. |

1. Use the authorized environment, disable GitHub autodeploy for this app, reserve a deployment window and agree on spend. Prepare a separate detached worktree so the upload contains no local `.env`. Configure the shared secrets and review the exact IaC plan. Validate that `app` and `postgres` each have one replica, the private network is enabled, the database has no TCP proxy, and the database volume will be preserved.
2. After authorization, link the clean worktree to the approved Railway environment and run the following. Apply the plan only after checking that it targets the intended environment and preserves existing resources. Set the shell variable `reviewed_sha` to the exact separately authorized commit. Capture the deployed image identities and Git SHA.

   ```sh
   git show --no-patch --oneline "$reviewed_sha"
   git worktree add --detach /tmp/supportpilot-approved-release "$reviewed_sha"
   cd /tmp/supportpilot-approved-release
   railway link
   railway config plan
   railway config apply
   railway up --service postgres --detach
   railway deployment list --service postgres
   ```

3. Before uploading the app, attach the authorized app domain and set the shared canonical HTTPS origin to match it. Confirm private Postgres is healthy and its shared connection URI is set. Then upload and inspect the app:

   ```sh
   railway up --service app --detach
   railway deployment list --service app
   ```

   Keep the database private. Verify `/api/health` and `/api/ready` against the actual URL. The app connects to Postgres using password authentication over Railway’s isolated network. It applies packaged SQL in order under an advisory lock and checks immutable checksums on subsequent starts. The default profile seeds approved offline policies at boot. Live embeddings require the separately authorized seed procedure. Readiness includes the catalog associated with the selected embedding mode.
4. Observe deployment result, logs and reservation delta. From a fresh browser, verify access denial, reviewer admission, same-origin cookies, SSE, WSS, citation, receipt and the authorized device/provider checks. Preserve dated evidence. The public URL and exact Railway edge behavior remain validation gates until observed.

### Reviewer profile and public acceptance

Keep the checked-in Railway IaC as the zero-spend bootstrap. After approval for provider use, set the following app variables directly in the approved Railway environment. Retain the exact canonical HTTPS origin and share the admission code through an approved private channel. Record the effective configuration with secret values omitted. Review the plan before any future IaC apply because its bootstrap values disable the paid profile.

| Variable | Reviewer value |
|---|---|
| `SUPPORTPILOT_RAG_MODE` | `offline`, with approved synthetic policies and pgvector |
| `SUPPORTPILOT_TOOLS` | `provider`, for the bounded Responses planner |
| `SUPPORTPILOT_LIVE_VOICE` | `1`, for microphone transcription |
| `SUPPORTPILOT_LIVE_CHAT` | `0`. Use the separate local streaming profile for provider-generated text deltas. Grounded published replies and tool progress use SSE in the reviewer profile. |
| `SUPPORTPILOT_ALLOW_PAID` | `1` only for the approved reviewer window |
| `SUPPORTPILOT_RESERVATION_LIMIT_MILLS` | Approved positive integer up to 900, sized for the reviewer window. One connection plus a full quote reserves up to 36 mills. Include the pre-submission public smoke in the allocation. |
| `OPENAI_API_KEY` | Server-only project secret with Responses and Realtime transcription access. |

In the authorized deployment window, record the actual HTTPS URL, full commit SHA, both image identities and each result.

1. From a fresh Chrome profile, load the URL and check 200 from `/api/health` and `/api/ready`. Verify the app uses trusted TLS, PostgreSQL has no public endpoint, and an unauthenticated or cross-origin session is denied.
2. Enter the admission code privately. Check a Secure, HttpOnly, host-only cookie. Ask the invoice question from O1 and verify the cited policy and SSE progress. Ask for a private fee before verification and check escalation.
3. Verify the agreed synthetic account. Observe actual provider tool choices, the cited quote and live progress. Verify voice waveform, partial and final transcript, audible interruption and playback recovery through WSS. Confirm explicitly once, refresh and check the same receipt. Use an alternate synthetic account for the preflight if preserving the flagship receipt for the recording.
4. Check diagnostics contain scoped timings and safe model usage. Record ledger delta, device and browser, expected versus observed behavior and any failed item. Verify access in a clean profile with the intended reviewer permissions.

### Validate IaC types without a Railway account

With frontend dependencies installed, typecheck the file against the public Railway SDK types. This uses a temporary npm directory and does not contact a Railway project.

```sh
iac_tmp=$(mktemp -d)
npm install --prefix "$iac_tmp" --no-audit --no-fund --ignore-scripts railway@3.19.0
cp .railway/railway.ts "$iac_tmp/railway.mts"
apps/web/node_modules/.bin/tsc --noEmit --strict --skipLibCheck --target es2022 --module nodenext "$iac_tmp/railway.mts"
```

## Restart, recovery and rollback

- A normal restart runs `python -m supportpilot.release`. Reapplying matching migrations is a no-op. Check liveness, readiness and scoped receipts after restart. Cancel an abandoned turn by starting a new one or let its lease expire. The browser can reconnect without recreating a recorded action.
- If readiness fails, check private DNS, permissions, packaged schema version, and configured RAG seed. Never reset the database or reservations to recover. Make an authorized backup before any schema operation. The migration-only command inside the app image is `/app/.venv/bin/python -m supportpilot.release migrate`.
- After a bad release, disable paid variables if needed and restore the last verified compatible Railway app deployment in **Deployments**. Preserve the same database volume, role, workspace and reservation ledger. Compare the prior image’s migration manifest to the database before restarting it. If there is a newer schema the old image refuses, build a compatible forward fix and review it. Avoid destructive downgrades. A first deployment has no verified earlier image to roll back to.
- Resource budgets are separate from OpenAI reservations. Published Hobby pricing starts at $5 per month with included usage. As a planning example, two services together averaging 0.5 GB RAM and 0.1 vCPU for 24 hours use about **$0.23** of compute at published rates, before storage, egress or plan minimums. Approve a workspace compute alert and hard limit before opening access. The measured usage and any bill will depend on actual resource use. [Railway pricing](https://docs.railway.com/pricing) · [Compute cost controls](https://docs.railway.com/pricing/cost-control)
