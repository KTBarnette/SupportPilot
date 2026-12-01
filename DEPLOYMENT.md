# SupportPilot deployment and rollback

The [cloud deployment runbook](CLOUD_RUNBOOK.md) is the current operator path. This page preserves the local production rehearsal and the earlier Railway configuration for reference. A Railway deployment would require its own authorization, cost decision and edge verification.

## Production recovery

The deployed zero-spend app is `a671e6b406698cc03f2c5391bfba9335c3a58bf3`. The rollback app is `86b089466b6c5c41440060601afe0fe31b8a6455`. The recovery changes cover policy phrasing and a browser reload path for failed session startup. If a page retained across Cloudflare session expiry says the conversation or access is unavailable, reload it and complete the existing Cloudflare login. Then unlock the app if prompted.

1. Build the ARM64 app from the exact approved recovery source commit. Record its image ID and digest-specific scan disposition. Keep the accepted app image ID as the rollback target. The reviewed recovery changes require no schema migration, new service, or ingress rule.
2. After deployment approval, use the existing `supportpilot-cloud` project, `review.env`, `compose.yml`, `oci-limits.yml`, and the accepted image overlay. Apply a final override for the approved app image only. Confirm the rendered configuration quietly and recreate only `app` with `--no-build --pull never --no-deps --wait`. Preserve the database volume, proxy, tunnel, and current access policy.
3. Keep provider flags and admission cap at zero. Use real Chrome to confirm Cloudflare login, app unlock, the event stream, policy citation, and the independent-session boundary. Compare the database ledger and receipt counts with the pre-deploy snapshot.
4. If checks fail, remove the candidate override and recreate only `app` with the accepted baseline overlay and the same Compose options. Verify readiness, browser admission, and unchanged data. Use the separately [approved Gate 2 procedure](GATE1_RESULTS.md#gate-2-execution-plan) for live provider access and restore the approved zero-spend image and profile afterward.

### December 1, 2026 recovery evidence

- **Hosted baseline, manual and read-only.** OCI runs app revision `86b0894` with app image `sha256:77112f5f988b3ab7f12eeceda9c01a0a6b00e3416e59bc14941079a29b272caf`. The app and database were healthy, `nginx -t` passed, and HTTPS and its unauthenticated session POST returned the Access redirect. Chrome reproduced **Conversation unavailable** and a reload opened the Cloudflare sign-in page. Fresh operator authentication and post-fix smoke are pending. The current profile is offline for RAG and tools. The provider credential is absent, paid/chat/voice flags and the cap are zero, and the read-only ledger is `0|0|0`. Three historical receipts remain. The `pro-fee` recording fixture has zero receipts.
- **Recovery source and build.** Runtime source `a671e6b406698cc03f2c5391bfba9335c3a58bf3`. The exact `git archive` ARM64 build produced manifest `sha256:543492b2413d42f632f5d7ead2801b78421bf30d1eadb420593435211eed03cc`. The single-platform transfer archive SHA-256 is `c432b612920b2df4027c20625d75e34d0e11318295be2029829ceac46b98b827`. Retain the current app image for rollback.
- **Local, deterministic and mocked.** `uv run --locked --offline ruff check .` and `uv run --locked --offline pytest -q` passed with 76 tests. The clean container web build, `npm run lint`, `npm run typecheck`, and `npm audit --audit-level=high` passed. The audit was initially blocked by the existing ESLint transitive `cross-spawn` lock entry. The lock now uses a patched version within ESLint's declared range.
- **Local Compose and Chromium.** The M3 evaluator passed 44 policy cases and four pgvector ranking checks. `foundation.spec.ts rag.spec.ts` passed 6, `chat.spec.ts` passed 6, `release.spec.ts` passed 2 against the exact candidate image on loopback HTTPS, `integrated-voice.spec.ts` passed 1 after the M5 evaluator loaded the required fixtures, and `observability.spec.ts voice.spec.ts` passed 11 in the M6 profile. These runs used local databases, simulated signals and deterministic provider adapters. They demonstrate the route, access recovery, deltas, cancellation, durable receipts, isolation and audio interruption paths under test. Physical mic, provider credentials, provider usage and Loom playback remain open.
- **Exact-image scan.** Trivy 0.76.2 reported zero secret matches, 37 high findings and one critical finding. The affected package versions for those findings match the read-only installed package inventory from the deployed app. The initial cached draft contained an older `zlib1g`; the runtime rebuild brought it to the deployed version before packaging. Record explicit disposition of the retained findings against the candidate digest before deployment.
- **Authorized deployment.** The exact ARM64 image was transferred and verified by archive checksum and manifest. Only the app container was replaced. Readiness returned HTTP 200, public unauthenticated HTTPS returned the Access redirect, and the app denied missing and malformed assertions with HTTP 401. A read-only invocation of the deployed resolver verified both invoice phrasings returned 45 days with `r03`, the contract question required verification, and weather escalated. The ledger stayed at `0|0|0`, and the three existing receipts remained. The new app runs as UID 10001 with all capabilities dropped, no privilege escalation and no display. MiniZip is absent, consistent with the [Debian disposition for CVE-2023-45853](https://security-tracker.debian.org/tracker/CVE-2023-45853). The user authorized the retained findings under the documented mitigations. Authenticated browser acceptance, private audio playback and the authorized live run remain pending. No provider calls were made.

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
