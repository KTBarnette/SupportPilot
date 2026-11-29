# SupportPilot public release authorization request

Status: **Gate 1 complete for operator-only access.** The proposals and prior state below are retained as a decision record. Gate 2 spending and profile activation, release deployment, commits, pushes, merges, reviewer invitations, Loom publication and submission await applicable authorization. [Gate 1 evidence](GATE1_RESULTS.md) · [Current release decision](FINAL_RELEASE_AUDIT.md)

Prepared hostname: `supportpilot.kylebarnette.app`

Existing instance: `supportpilot-prod` in `us-chicago-1` (1 OCPU / 8 GB). No second VM is proposed.

## Gate 1 — Public ingress (Access, tunnel, DNS)

### Proposed action

1. Rebuild the app image on the existing VM so it includes Access JWT verification (`PyJWT` + origin middleware). Retag and rescan. Re-run the private smoke against the new digest before exposing the hostname.
2. Create one Cloudflare Access self-hosted application for `supportpilot.kylebarnette.app`.
   - Identity: email OTP for the approved operator email only.
   - Default deny. No bypass. No reviewer emails until Gate A/B passes.
   - Short session duration.
3. Create one remotely managed named Cloudflare Tunnel.
   - Public hostname `supportpilot.kylebarnette.app` → `http://proxy:8080`.
   - HTTP Host Header = `supportpilot.kylebarnette.app`.
   - Enable Protect with Access with the team domain and Application Audience (AUD).
4. Regenerate `nginx.conf` with `ACCESS_JWT='$http_cf_access_jwt_assertion'`, put the team domain and AUD into `review.env` as `SUPPORTPILOT_ACCESS_TEAM_DOMAIN` / `SUPPORTPILOT_ACCESS_AUD`, recreate app and reload proxy.
5. Point only `supportpilot.kylebarnette.app` DNS at that tunnel.
6. Write the tunnel token into `deploy/cloud/tunnel-token` (mode 0600, owner UID 65532). Start `docker compose --profile edge up -d --no-build tunnel`.
7. Execute external Gate A/B from a clean Chrome profile. Keep `pro-fee` unused for that gate. Ledger must stay `0|0|0`.

### Connector command already prepared

```text
tunnel --no-autoupdate --protocol http2 run --token-file /run/secrets/tunnel_token
```

HTTP/2 is forced so the connector uses TCP 7844. Tunnel QUIC would use quic-go, not OpenSSL; forcing HTTP/2 is still the prepared transport.

### Risks

- Publishing the hostname exposes the app to the internet behind Access. A misconfigured Access policy or missing Protect with Access would rely on the origin JWT check and the trusted-connector IP (`10.238.247.2`).
- The pinned cloudflared image still has three high scanner findings (see Gate notes below). Starting it accepts those residual risks until a newer official image appears.
- Rebuilding the app changes the verified digest and requires a private smoke recheck before ingress.
- DNS changes can affect other names if the wrong record is edited. Only the SupportPilot hostname is in scope. Do not touch ChurnLab.

### Costs

- No new OCI compute. Gross infrastructure remains the existing A2 instance under the $25 cap. Promotional balance was last read at $300 available of $300 through 2026-12-28 23:59:59 UTC. Expected out-of-pocket infrastructure: $0.
- Cloudflare Free / Zero Trust seats are assumed already available for the operator email. No paid Cloudflare add-on is proposed.
- Gate A/B keeps AI provider spending disabled. Estimated AI cost for Gate 1: $0.

### Approval required

Explicit approval to rebuild the app for Access JWT, create Access and the named tunnel, change DNS for `supportpilot.kylebarnette.app`, start the connector, and run external Gate A/B.

## Gate 2 — Hosted live acceptance (Gate C)

### Proposed action

After Gate 1 passes, enable a separately approved live profile with a scoped provider key, reservation ceiling, and operator present for emergency stop. Follow `HOSTED_ACCEPTANCE.md` Gate C. Preserve cumulative ledger evidence. Disable paid flags and remove the key when the window ends.

### Risks

- Real provider spend and possible voice/microphone exposure.
- Budget overrun if the ceiling or key is mishandled.

### Costs

- Proposed initial combined reservation ceiling: **34 mills** ($0.034 admission accounting), with estimated provider charges about $0.022 for the chat/cancel plus bounded voice window documented in `HOSTED_ACCEPTANCE.md`. Historical local suite spend is not a credit.
- Infrastructure cost unchanged.

### Approval required

Separate explicit approval for provider spending, live chat/voice flags, and the reservation ceiling before any key is placed on the VM.

## Gate 3 — Submission package

### Proposed action

Commit and open a PR for the uncommitted release-engineering files, finalize README/architecture/reviewer docs if needed, run CI, record the Loom from `DEMO_SCRIPT.md`, and send the `SUBMISSION.md` email with the three verified links.

### Risks

- Publishing source or the Loom before hosted gates pass would present an incomplete demo.
- The submission email is irreversible once sent.

### Costs

- $0 infrastructure. Loom is operator time only.

### Approval required

Separate approvals to commit/push/merge, publish the Loom, grant reviewer Access emails if needed, and send the submission email.

## Residual security notes carried into Gate 1

| Item | Disposition |
|---|---|
| cloudflared CVE-2026-107494 / CVE-2026-124709 (`libssl3t64`) | OpenSSL QUIC defects. Tunnel transport is quic-go or, when forced, HTTP/2 + Go TLS. No Debian trixie fix. Present in the image filesystem; not cleared. |
| cloudflared CVE-2026-124851 (`libzstd1`) | Fixed in Debian `1.5.7+dfsg-1+deb13u1`. No newer official cloudflared image yet. Distroless image cannot be patched in place. |
| App/DB scanner rows | Previously dispositioned; unchanged. |
| Origin Access JWT | The current deployed Gate 1 image validates origin HTTP JWTs; the connector protects public WebSocket upgrades. The local release proposal adds origin validation to the WebSocket handler. |

## Immediate rollback after Gate 1 activation

```sh
dc --profile edge stop tunnel
# Optional hard hold:
dc stop proxy app db
```

Do not run `down -v`. Revoke Access sessions and rotate the tunnel token if the route must stay closed.
