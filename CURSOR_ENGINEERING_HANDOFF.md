# SupportPilot engineering handoff — November 28, 2026 Central

Cursor resumed the existing personal OCI deployment after the Codex usage cutoff. No second VM was created, no DNS or tunnel change was made, and no AI provider call was issued. Public release is **NO-GO**. The November 28 security-closure pass is in [section 12](#12-security-closure--november-28-2026-1040-pm-central). SSH was restored after the rpcbind reboot; the cause and the post-reboot checks are in [section 13](#13-ssh-recovery--november-28-2026-1124-pm-central). The final private gate, including a normal reboot, is in [section 14](#14-final-private-release-gate--november-28-2026-1135-pm-central). Security closure and the authorization request are in [section 15](#15-final-security-closure-and-authorization-request--november-28-2026-1145-pm-central) and [PUBLIC_RELEASE_AUTHORIZATION.md](PUBLIC_RELEASE_AUTHORIZATION.md). Do not replace the instance. Public release stays unauthorized.

## 1. Reconciled initial state

Codex had already finished more of the private smoke than the cutoff note suggested. The last VM evidence file, `~/supportpilot-release/private-stage-retest.log`, was written at 2026-11-29 04:09:05 UTC (10:09 PM Central). The reported cutoff was about 10:11 PM Central. That log ends with a passing two-session smoke, an app/database restart, a passing persistence check, idle container stats, and ledger `0|0|0`.

Present when this session connected:

- Instance `supportpilot-prod`, `VM.Standard.A2.Flex`, 1 OCPU, 8 GB, Ubuntu 24.04 ARM64, Chicago AD-1. Launch journal: `~/.oci/supportpilot-personal/a2-resources.json`. Launch window started 2026-11-29 03:59:08 UTC. Planned review end 2026-12-20 03:59:08 UTC. Teardown deadline 2026-12-22 03:59:08 UTC.
- Host uptime about 21 minutes. `nproc` reported 2. Firewall service active. Docker 29.10.1. No interrupted `docker build`, Trivy, or Compose process.
- Images present: app `sha256:42ce32ab69eede94ff32c47867b733cc22b5e4671c2167e8d7e467b19eef7923`, database `sha256:6294d4807df98630e882756c5f364fa1c62d30a55ff7ddefda51f960c70ebde9`, old NGINX `sha256:dc48b7a872a79fb541ba5081d320b11b549231bc63ba465a7495afaa7d2ebcb8` (nginx 1.31.0, Alpine 3.23.4, built 2026-05-13), cloudflared `sha256:b94b96edf2c9c4360f8879c8580cfaa99077f19c849ec595ca2f711b27d4f344`.
- Containers `app`, `db`, and `proxy` were up, with empty host port bindings. The first Compose start had failed because the app image was unreadable by UID 10001. A rebuild with a looser extract umask produced the app image above, and the retest log recorded the healthy stack.
- Trivy 0.76.2 had already scanned all four images. Secret findings were zero. The database runtime-filesystem scan had no vulnerability entries. The NGINX image still had one critical and 63 high findings. The ingress fixture was copied to the VM and had not been run. `a2-backup.py` existed only on the workstation. The VM had not been rebooted.

Local git, unchanged by the cutoff itself: branch `codex/release-engineering-closure` at `78fc92c`, one commit ahead of origin. Pre-existing uncommitted work was `CLOUD_RUNBOOK.md`, untracked `OCI_PRIVATE_STAGING.md`, `deploy/cloud/bootstrap-oci-host.sh`, and `deploy/cloud/oci-limits.yml`. Those files were kept. The workspace `oci-limits.yml` is still the older two-OCPU overlay (`cpus` plus a 3 GB database cap). The VM uses the bundle file with `cpu_shares` and 1,536 MB app/database limits. Do not copy the workspace overlay onto the VM.

The OCI CLI security token for `SUPPORTPILOT_PERSONAL` was already expired. Instance, NSG, and cost reads could not be repeated through the API. The launch script is the record of the created rules: one stateful NSG ingress, TCP 22 from the operator IPv4 `/32`, and an empty subnet ingress list. Egress was limited to DNS, HTTP, HTTPS, NTP, and Cloudflare 7844.

## 2. Work completed by Cursor

- Reconnected with the existing key and known-hosts file. Confirmed a second key-only sudo session after reboot.
- Left the app and database images in place. Rebuilt only the proxy from current official nginx 1.31.10 Alpine plus `apk upgrade`.
- Recreated the proxy, reran `nginx -t`, and ran the isolated ingress fixture against the rebuilt image.
- Confirmed the original smoke evidence, then the receipt row, ledger, pgvector, and migration count after a host reboot.
- Took the encrypted logical backup the existing script describes and restored it into a disposable database on the same server.
- Prepared the tunnel files without starting the connector or changing DNS.
- Did not upgrade the OCI account, add billable resources, use SYMin, merge, publish source, or submit the assessment.

## 3. Files and configurations changed

Workstation repository, uncommitted:

- `deploy/cloud/compose.yml` — proxy image is now `supportpilot-cloud-proxy:b1afba8-nginx1.31.10-apk`.
- `deploy/cloud/Dockerfile.proxy` — pinned nginx 1.31.10 base, then `apk upgrade`.
- `CLOUD_RUNBOOK.md` — build that proxy image and do not reuse the May 2026 digest. Codex's earlier umask note remains.
- `HOSTED_ACCEPTANCE.md` — pointer to this file. External gate checkboxes stay open.
- `OCI_PRIVATE_STAGING.md` — current-state banner and continuation section. The older A1 capacity record stays.
- `CURSOR_ENGINEERING_HANDOFF.md` — this file.

VM, under `~/supportpilot-release`:

- `deploy/cloud/compose.yml` and `a2-ingress-fixture/compose.fixture.yml` use the same proxy tag.
- `deploy/cloud/Dockerfile.proxy` and `proxy-rebuild/Dockerfile` hold the recipe that was built.
- New evidence: `proxy-candidate-trivy.json`, `proxy-rebuilt-trivy.json`, `ingress-trusted.log`, `ingress-rogue.log`, `pre-reboot-receipt.sha256`.
- A copy of this handoff is in `evidence/CURSOR_ENGINEERING_HANDOFF.md`.

Operator directory, outside git:

- Encrypted backup and checksum in `~/.oci/supportpilot-personal/backups/`.
- Fernet key `~/.oci/supportpilot-personal/a2-backup-fernet.key`, mode 0600. Do not print or commit it.
- Local ingress fixture Compose updated to the rebuilt proxy tag.
- A local virtualenv at `~/.oci/supportpilot-personal/.venv` holds `cryptography` 50.0.2 so `a2-backup.py` can run. It is not a project dependency.

Unchanged on purpose: app image, database image, cloudflared pin, empty `tunnel-token`, `review.env`, workspace `oci-limits.yml`, and ChurnLab.

## 4. Deployed runtime and image digests

| Artifact | Identity |
|---|---|
| Runtime commit | `b1afba8ba12f463d01f1db1c0d87fcfba78377b3` on both app and database image labels |
| Operational handoff | `ef9dc9fb5c69d124cd35f0f6d67bc105342620a6` in the VM `git-shas` file |
| Documentation checkout | `78fc92c5a94162012e73419bd42ef41c85ec6b8a`, plus the uncommitted files above |
| App | `sha256:42ce32ab69eede94ff32c47867b733cc22b5e4671c2167e8d7e467b19eef7923`, tag `supportpilot-cloud-app:b1afba8`, linux/arm64 |
| Database | `sha256:6294d4807df98630e882756c5f364fa1c62d30a55ff7ddefda51f960c70ebde9`, tag `supportpilot-cloud-db:b1afba8`, linux/arm64, pgvector 0.8.7, five migration checksum rows |
| Proxy base | `nginx@sha256:0479a5870f142f22fef1c11983253f4dee7fb63ed3e5483e751950493cd7812d`, nginx 1.31.10, Alpine 3.24.4, created 2026-11-23 |
| Proxy running | `sha256:8d428388da9c8415605e40784b3e128e9d3d660c167dc233175faf9ac4c3da3c`, tag `supportpilot-cloud-proxy:b1afba8-nginx1.31.10-apk` |
| Tunnel image, not running | `cloudflare/cloudflared@sha256:b94b96edf2c9c4360f8879c8580cfaa99077f19c849ec595ca2f711b27d4f344`, user `65532:65532` |
| Origin configured, not published | `https://supportpilot.kylebarnette.app` |
| PostgreSQL | `shared_buffers=128MB`, `work_mem=4MB`, `maintenance_work_mem=64MB`, `max_connections=100` |

After reboot the three containers returned healthy, with `restart: unless-stopped`, empty host port bindings, paid flags at zero, and no `OPENAI_API_KEY`.

## 5. Hosted acceptance results

Scanner and command evidence is on the VM under `~/supportpilot-release/evidence/` and in `private-stage-retest.log`. These are private VM results. They do not close external Gate A or Gate C.

| Check | Result |
|---|---|
| App and database readiness | Pass. Both containers healthy before and after reboot. `nginx -t` passed on the rebuilt proxy. |
| SSE, offline RAG, escalation | Pass, from Codex's retest at 04:08 UTC. Two independent sessions, seven SSE turns, slowest completion 1.148 seconds. Invoice answer matched the November 30 policy window. The weather turn escalated without citations. |
| Tool orchestration and confirmation | Pass in that same run. At least three tool steps, confirmation required, synthetic `starter-flex` quote at 0 cents. Text acceptance was not treated as confirmation. The other session received 404 on the accept route. Replay returned the same receipt. |
| Durable receipt | Pass. One row before and after reboot. SHA-256 of the receipt text: `f1d01b4291b59660a0c03a20f73a7bebf74aad0d5467730593f6698f1ef03b8d`. |
| Session isolation | Pass in the retest. Distinct cookies, and the second session's snapshot had no receipt. |
| Voice infrastructure | Pass as a negative check. The app WebSocket completed and returned `Live voice is disabled.` No provider call. |
| Restart and reboot | Pass. Codex restarted database and app and the in-window snapshot still showed the receipt. Cursor rebooted the host at about 04:31 UTC. Containers were healthy within about 30 seconds. Receipt digest, ledger `0|0|0`, two sessions, five migrations, and pgvector 0.8.7 matched. |
| Snapshot after the verification window | Expected application behavior, not data loss. `support_policy_bindings` expires 15 minutes after verification. About six minutes after expiry, the stored cookie's snapshot correctly listed no receipts while the database row remained. Do not treat a later run of `a2-private-smoke.py` as a failed restore. |
| Ingress fixture | Pass on the rebuilt proxy. Trusted client: host, origin, sanitized headers, SSE, WebSocket, rate limit, concurrency, and recovery. Rogue client: untrusted network could not spoof the client address. Fixture containers were removed. |
| Provider spend | Pass. Ledger remained `0|0|0`. Paid, live chat, and live voice flags are `0`. RAG and tools are `offline`. |
| External Chrome, Access OTP, public HTTPS | Not run. The tunnel is off. |
| Live microphone and Gate C | Not run. No spend authorization was used. |

## 6. Measured infrastructure performance

Host: 7,929 MB RAM, 48 GB filesystem, 2 vCPUs for the 1 OCPU A2 shape.

During the two-session smoke, Docker stats peaked at about 50% for the app and 88% for the database. Those percentages are of one CPU, so the burst stayed inside a single vCPU. Proxy CPU stayed at 0%. App memory stayed near 50–68 MB of its 1.5 GB cap, database near 30–34 MB of 1.5 GB, and proxy near 2.7 MB of 128 MB. No OOM, restart loop, or SSE gap was recorded. The slowest turn finished in 1.148 seconds.

After the proxy rebuild and fixture, idle use was about 855 MB host memory with 7.0 GB available, disk 8.5 GB of 48 GB (18%), and load average 0.28. Immediately after reboot, with caches cold, the app was about 85 MB, the database about 54 MB, and the proxy about 10 MB, with 7.3 GB still available.

The single-OCPU shape is suitable for this private stack and for two synthetic reviewer sessions. It is not a build machine while reviewers are active, and it has not been measured with a live voice connection. Keep one app worker. Do not add the two-OCPU CPU caps.

## 7. Security findings and remediation

Trivy 0.76.2, vulnerability and secret scanners, cache populated on the VM at 04:04 UTC. No scan reported a secret.

**NGINX, remediated.** The May 2026 image had 264 vulnerability entries, all with upstream fixes: 1 critical, 63 high, 95 medium, 103 low, 2 unknown. The critical entry was CVE-2026-111497 in `brotli-libs` 1.2.0-r0, fixed in 1.2.1-r0. High findings were Alpine packages (`curl`, `libcurl`, `libcrypto3`, `libssl3`, `libexpat`, `libxml2`, `pcre2`, `musl`, and others), not a finding in the nginx binary itself. The proxy was not published on a host port, and this Compose file does not enable the XSLT module. Reachability was low, and the packages were still upgraded.

Current official `nginx:1.31-alpine` reduced that set to 6 high and 7 medium, all in `libxml2` 2.13.9-r3. `apk upgrade` moved `libxml2` to 2.13.9-r5 and also upgraded `zlib`, `zstd-libs`, and `libexpat`. The rebuilt image scan lists no vulnerabilities and no secrets. The running proxy ID is the digest in section 4. Ingress regression passed.

**Still open, not waived.**

- App image: 1 critical, 38 high, 139 medium, 102 low, 19 unknown. All 39 critical/high entries have no fixed version in this database. The critical entry is CVE-2023-45853 in `zlib1g`, status `will_not_fix`. The existing audit records Debian's MiniZip non-applicability for that CVE. The scanner result remains. High packages include util-linux, ncurses, libx11, libsndfile, systemd libraries, gzip, and perl-base. The app container is non-root, drops all capabilities, sets `no-new-privileges`, has no mounts, and has no host port.
- Database layered scan: 1 critical and 25 high, including CVE-2025-68121 in a Go `stdlib` build. The separate runtime-filesystem scan of the exported root was empty, which matches the earlier finding that the vulnerable `gosu` binary is not the runtime path. That distinction stays in force. Do not describe the layered database scan as clean.
- cloudflared, not running: 5 high, 28 medium, 14 low, 4 unknown. Three highs have fixes (`libzstd1`, `golang.org/x/net`, `zlib1g`). Two OpenSSL entries are `fix_deferred` (CVE-2026-107494 and CVE-2026-124709). Rescan a newer digest before the connector is started. This session did not change the pin.
- `rpcbind` listens on port 111 on all interfaces. An external connect to 111, 80, 443, 3000, 5432, 6379, 8080, 2375, and 2376 did not succeed. Port 22 from this operator host did. The host firewall drops other new ingress. The launch NSG allows only the operator `/32` to TCP 22. The live OCI rule list was not re-read because the CLI session had expired.
- SSH: root login no, password authentication no, public-key authentication yes. The firewall has one SSH source, and it matched the current peer.
- Docker listens on its local socket only. Published container bindings are empty. The database network is internal. The proxy and database `PORTS` column shows image-exposed 80 and 5432 without a host address.
- Tunnel token is mode 0600 and zero bytes. No tunnel container exists.

## 8. Current financial status

No new billable resource was created. No AI provider spend was added.

List-price accrual for this VM is about $0.033 per hour: $0.014 per OCPU-hour, $0.002 per GB-hour for 8 GB, and about $0.0029 per hour for a 50 GB balanced boot volume. From 03:59 UTC to about 04:35 UTC that is roughly $0.02. The 23-day gross estimate remains $18.19, under the $25 gross cap.

The prior session reported $300 promotional credit and $0 used before launch, with promotional expiration December 28, 2026 at 5:59:59 PM Central. This session could not re-read Cost Analysis. The CLI token expired at Unix `1795926191`. Refreshing it needs the operator in Oracle's browser flow. Until that refresh, treat the live balance as unverified and do not provision anything else.

Maximum out-of-pocket remains $0 only while those credits cover the actual invoice. Teardown still has to finish by the recorded deadline, 2026-12-22 03:59 UTC, and before the promotion ends.

## 9. Remaining blockers

1. Operator must refresh `SUPPORTPILOT_PERSONAL` before anyone relies on a new cost or NSG API reading.
2. Public ingress is not approved. `tunnel-token` is empty. DNS for `supportpilot.kylebarnette.app` was not changed. Cloudflare Access was not configured.
3. Before activation, pull and scan a newer cloudflared. The current pin still has five high findings.
4. External Chrome Gate A/B is still open: Access OTP, cookie flags in a browser, wrong host, and cache behavior.
5. Gate C stays closed. Do not set `SUPPORTPILOT_ALLOW_PAID` or put a provider key on the VM without a new spend approval.
6. App-image high and critical scanner entries have no fixed package version. They are disclosed, not cleared.
7. Reviewer access, Loom, and the submission email remain unauthorized.
8. Always Free A1 capacity was still unavailable when the A2 shape was chosen. Migration stays a later, separately authorized step. The encrypted backup and the procedure in `OCI_PRIVATE_STAGING.md` are the current recovery path.
9. Workspace `deploy/cloud/oci-limits.yml` must not be deployed over the VM's 1 OCPU file.

## 10. Public release decision

**NO-GO.**

The private VM is fit to leave running through the approved window. It is not fit to publish. Opening `supportpilot.kylebarnette.app` still requires an explicit operator approval, a rescanned cloudflared image, a non-empty token owned by UID 65532, Access in front of the hostname, and a passing external Gate A/B. Gate C and submission stay separately gated.

## 11. Completion estimate

Application engineering closure was already recorded as GO on `b1afba8`. Private cloud staging is now in place: the VM, zero-spend functional path, reboot, backup, and NGINX package remediation are done.

Overall submission readiness is about **75%**. The remaining active work, after the operator approves each gate, is about **4–6 hours**:

- 15 minutes to refresh the OCI session and read the credit balance.
- 1.5–2.5 hours for the tunnel, Access, DNS, and external Chrome Gate A/B.
- 45–75 minutes for Gate C if a spend cap is approved.
- 1–2 hours for reviewer access, the screen-and-webcam Loom, and the submission check.

Calendar room remains. The review window in the launch journal runs through December 20, 2026, with teardown by December 22, and the promotion ends December 28 at 5:59:59 PM Central.

## 12. Security closure — November 28, 2026, 10:40 PM Central

Public release remains **NO-GO**. No second VM, DNS change, tunnel start, or provider call was made. The app and database images were not rebuilt. The running containers were not recreated. Completed private-acceptance logs were left in place.

### OCI

`oci session refresh` failed: the CLI reported that the session is no longer valid. Browser authentication is required. This pass did not re-read instance lifecycle, promotional balance, consumption, promotion expiration, or the live NSG. The last API evidence is still the launch journal: one `supportpilot-prod` A2 instance, one VCN, SSH ingress only from the operator IPv4 `/32`, empty subnet ingress, and egress limited to DNS, HTTP, HTTPS, NTP, and Cloudflare 7844. No duplicate instance was created by this pass.

### Application image

The 1 critical and 38 high findings are installed Debian packages in the final filesystem, confirmed from `app-final-trivy.json` and `dpkg` inside the running container. `apt-get upgrade` had already been applied at build time. None of these entries has a bookworm fixed version in that scan. A trixie base would replace the pinned `python:3.13.13-slim-bookworm` image and the pinned `espeak-ng` bookworm package, so it was not applied.

| Finding | Runtime evidence | Disposition |
|---|---|---|
| CVE-2023-45853, critical, `zlib1g` 1:1.2.13.dfsg-1, Trivy `will_not_fix` | `libz.so.1` does not contain `zipOpenNewFileInZip4_64` or `zipOpenNewFileInZip4`. No MiniZip files and no `minizip` package. | Not reachable. Debian's tracker ignores bookworm because `contrib/minizip` is not built in this version; MiniZip packaging starts at `1:1.2.13.dfsg-2`. Trivy maps that ignored state to `will_not_fix` and still lists it. [Debian tracker](https://security-tracker.debian.org/tracker/CVE-2023-45853) |
| CVE-2026-85091, high, same `zlib1g` | `gz_vacate` is absent. That writer path arrived in zlib 1.3.1.2. This library is 1.2.13. | The named function is not in the binary. Debian still marks bookworm vulnerable and issued DSA-6613-1 for trixie only. Scanner row stays. [Debian tracker](https://security-tracker.debian.org/tracker/CVE-2026-85091) |
| CVE-2026-27171, not in the Trivy high list | `crc32_combine64` is present in `libz.so.1`. Debian marks bookworm vulnerable with no DSA and trixie fixed. | Accepted residual outside the scanner's high set. SupportPilot does not expose `crc32_combine` to requests. Moving to trixie would change the verified base. |
| CVE-2026-88806, `libx11` | `espeak-ng` itself does not link X11. `libpcaudio` pulls PulseAudio, which loads `libX11`. No `DISPLAY` and no X server. | Accepted residual. Removing `libx11` breaks the dynamic loader for the speech binary. The bug needs a malicious X server. Debian status `fix_deferred`. |
| CVE-2026-37555, `libsndfile1` | Loaded transitively by PulseAudio. Speech input is text on stdin, then WAV on stdout. | Accepted residual. No bookworm fix (`fix_deferred`). The process does not decode attacker-supplied audio files. |
| CVE-2026-16742, `libsystemd0` / `libudev1` | `systemd-homed` is not installed. Only `pam_mkhomedir` is present. The container is not PID 1 and drops all capabilities. | Accepted residual. `fix_deferred`. The homed signature path is not on this system. |
| CVE-2026-9538, `perl-base` | `Archive/Tar.pm` is not installed. | Accepted residual. The scanner attaches the source-package CVE to `perl-base`. The vulnerable module is absent. |
| CVE-2026-53613, CVE-2026-53615, CVE-2026-78410, util-linux; CVE-2025-69720 ncurses; CVE-2026-41992 gzip; CVE-2026-54369 `libacl1` | Essential bookworm packages. Status `affected` or `fix_deferred`, fixed version blank. Mount and partition bugs need a privileged local mount path. The app container drops all capabilities and sets `no-new-privileges`. | Accepted residuals. No package removal that preserves the verified runtime. |

### Database image

Every critical and high entry in `db-trivy.json` is the Go standard library inside the historical file `usr/local/bin/gosu` (Go 1.24.6). The critical item is CVE-2025-68121. The Alpine 3.24.4 package result in that same scan is empty. In the running container, `/usr/local/bin/gosu` is a symlink to `/sbin/su-exec`, a 67,312-byte helper dated October 8, 2025, not the Go binary. The earlier `db-runtime-trivy.json` filesystem export reported no vulnerabilities.

That clean export is the runtime exposure. It does not clear the layered scan. `trivy image` still sees the parent-layer ELF because the official Postgres image shipped `gosu` and this Dockerfile only replaced the path with a symlink. The unused bytes remain in the image history. The database image was not rebuilt. Replacing the official Postgres 17.12 base to delete that layer would change the verified database build.

### Cloudflare connector

Official `cloudflared` 2026.11.2, built 2026-11-23, linux/arm64, was resolved from the image index and pulled. It was not started.

- Candidate digest: `sha256:e7aa886b80a70c505d9b1ef4477f9402ef61d832eb89c1c094c2c5e719935f57`
- Version check: `cloudflared version 2026.11.2`
- Image user: `65532:65532`. The image has no shell and no apt, so the remaining packaged fix cannot be applied in a derived container.
- Trivy 0.76.2 at 2026-11-29 04:48 UTC: 0 critical, 3 high, 11 medium, 13 low, 2 unknown, 0 secrets. Report: `evidence/tunnel-candidate-trivy.json` on the VM.
- Compared with the November 12 image (`sha256:b94b96edf2c9c4360f8879c8580cfaa99077f19c849ec595ca2f711b27d4f344`, 5 high): CVE-2026-78661 (`golang.org/x/net`) and CVE-2026-85091 (`zlib1g`) are gone.
- Still open: CVE-2026-107494 and CVE-2026-124709 in `libssl3t64` 3.5.9-1~deb13u1, both `fix_deferred` with no fixed version; CVE-2026-124851 in `libzstd1` 1.5.7+dfsg-1, fixed by Debian in `1.5.7+dfsg-1+deb13u1`, not yet in this official image.

`deploy/cloud/compose.yml` on the workstation and on the VM now pins the 2026.11.2 digest. `docker compose --profile edge config --quiet` succeeded. Tunnel container count remained 0. The token file was still empty.

### Host

`rpcbind` was listening on 0.0.0.0:111 and [::]:111. Nothing in this deployment needs it. `nfs-common.service` was already masked, `/etc/fstab` has no NFS mount, `iscsid` does not require `rpcbind`, `iscsiadm` showed zero sessions, and the root filesystem is ext4 on `/dev/sda1`. Oracle's boot-volume path uses iSCSI or paravirtual storage, not the portmapper. [OCI iSCSI guidance](https://docs.oracle.com/en-us/iaas/Content/Compute/Tasks/updatingiscsidservice.htm)

`rpcbind.service` and `rpcbind.socket` were disabled and masked. Port 111 closed. Immediately afterward, `iscsid`, Docker, and SSH were still active, and the three SupportPilot containers were still healthy.

A reboot was then started to prove the mask survives boot. The follow-up SSH connected once before the shutdown finished, which was a false ready signal. TCP 22 then returned connection refused. Section 13 records the cause and the restored checks. The mask is confirmed after the recovery boot. Do not launch a replacement VM.

### Configuration

`deploy/cloud/oci-limits.yml` in the workspace now matches the running 1 OCPU file: CPU shares 1024/768/256/128 and memory limits 1536m/1536m/128m/192m for app, database, proxy, and tunnel. The retired two-OCPU overlay (`cpus: 0.90/1.00`, database `mem_limit: 3g`) is no longer in that file. A comment at the top says not to restore it. Before the reboot, Compose rendered those same shares and memory limits, and no container was recreated, so the live cgroup limits were left as they were. The VM copy of `oci-limits.yml` was updated to the same text before the reboot.

### Regression

No second private-acceptance smoke was run. Before the reboot, app and database stayed healthy, the receipt count and ledger were not rewritten, `nginx` was already on the remediated image, and the edge profile rendered without creating a tunnel container. The interrupted post-reboot checks completed after SSH was restored; see section 13.

### Release decision

**NO-GO.**

The connector pin, app/database dispositions, rpcbind removal, and post-reboot host check are recorded. The promotional balance was re-read at $300 available of $300 through 2026-12-28 23:59:59 UTC, and the NSG still has one TCP 22 rule from the operator `/32`. Public release still needs external Gate A/B and an explicit ingress approval. The connector image still has three high findings. The app image still has the scanner rows above; they are dispositioned, not deleted from Trivy output.

### Operator actions

1. Completed. The existing `SUPPORTPILOT_PERSONAL` session was re-authenticated in the browser for `us-chicago-1`. The session token is short-lived, so a later API read needs the same command again. Do not create a new tenancy, upgrade the account, or launch another instance.

2. Completed. SSH is restored. Leave `rpcbind` masked. Do not disable `supportpilot-firewall.service` or turn password authentication back on.

3. Do not start the Cloudflare tunnel, change DNS, or enable paid provider mode.

## Resume here

Do not launch another instance. Do not start the tunnel, change DNS, or enable paid mode. The private gate in section 14 passed. Section 15 closed the connector/JWT work that could be done offline. Approve Gate 1 in `PUBLIC_RELEASE_AUTHORIZATION.md` before any public action. The workspace `deploy/cloud/oci-limits.yml` is the 1 OCPU file. Do not put the retired two-OCPU caps back. Reconnect with:

```sh
ssh -i ~/.oci/supportpilot-personal/supportpilot-ssh \
  -o IdentitiesOnly=yes \
  -o UserKnownHostsFile=~/.oci/supportpilot-personal/a2-known-hosts \
  -o StrictHostKeyChecking=yes \
  ubuntu@$(cat ~/.oci/supportpilot-personal/a2-public-ip)
```

On the VM, the stack is `supportpilot-cloud` in `~/supportpilot-release/deploy/cloud`. The original `starter-flex` verification binding has expired, so its snapshot no longer lists the receipt. The row is still in the database. Section 14 recorded a new `pro-waived` receipt without consuming `pro-fee`.

## 13. SSH recovery — November 28, 2026, 11:24 PM Central

The `SUPPORTPILOT_PERSONAL` browser session was renewed and validated. `supportpilot-prod` was still `RUNNING` on the same address, shape, and 1 OCPU / 8 GB size. It is the only instance whose name starts with `supportpilot`. The promotional row that matched the launch record still showed $300 available of $300, through 2026-12-28 23:59:59 UTC. The NSG still has one ingress rule, TCP 22 from an IPv4 `/32`. The subnet security list still has no ingress rules. No second VM, boot volume, or public route was created.

### Root cause

`supportpilot-firewall.service` kept systemd's default dependency on `basic.target` and also declared `Before=ssh.socket`. `basic.target` is ordered after `sockets.target`, and `sockets.target` wants `ssh.socket`, so the unit formed a cycle. On the 04:50:11 UTC boot, the journal recorded `sockets.target: Job ssh.socket/start deleted to break ordering cycle`, and the console showed `SKIP ssh.socket`. The firewall unit itself finished, Docker started the three containers, and cloud-init finished. Nothing was listening on port 22, so the operator connection was refused. The host firewall was still passing that address; other probed ports timed out.

The rpcbind mask did not stop SSH. The previous boot had started `ssh.socket`, and the 04:50 journal names the ordering cycle. `sshd -t` passed once `/run/sshd` existed. The earlier exit 255 was only that missing directory in the emergency shell. `nft -c -f /etc/supportpilot/firewall.nft` passed. The table was not loaded yet because that shell had not started the firewall unit.

### Remediation

A one-time serial-console boot used `init=/bin/bash` on the existing volume. The unit was rewritten with `DefaultDependencies=no`, `After=sysinit.target netfilter-persistent.service nftables.service`, `Before=network.target ssh.service ssh.socket docker.service`, and `Conflicts=shutdown.target`. `exec /sbin/init` continued the boot. The same text is now in `deploy/cloud/bootstrap-oci-host.sh` on the workstation and on the VM. The firewall file and the SSH drop-in were not changed.

After the handoff, `ssh.socket`, `ssh.service`, and `supportpilot-firewall.service` were active, and this boot's journal had no ordering cycle. `sshd -T` still reports port 22, `permitrootlogin no`, `pubkeyauthentication yes`, `passwordauthentication no`, and `kbdinteractiveauthentication no`. The input hook is still policy drop, with one TCP 22 accept from the recorded operator address. `rpcbind.service` and `rpcbind.socket` are masked and inactive. From the operator, port 22 connects, and ports 80, 443, 111, 5432, 8080, 2375, and 2376 time out.

### Post-reboot acceptance

| Check | Result |
|---|---|
| Containers | `app`, `db`, and `proxy` healthy or up, restart count 0, same image IDs as section 12 |
| Receipt | 1 row, SHA-256 `f1d01b4291b59660a0c03a20f73a7bebf74aad0d5467730593f6698f1ef03b8d` |
| Ledger | `0\|0\|0` |
| pgvector | 0.8.7 |
| Migrations and sessions | 5 and 2 |
| Paid mode | `SUPPORTPILOT_ALLOW_PAID=0`, `SUPPORTPILOT_LIVE_VOICE=0`, no `OPENAI_API_KEY` |
| Tunnel | token mode 600, 0 bytes, no tunnel container |
| Storage path | `iscsid` and Docker active; root remained the existing volume |

The recovery console connection was deleted after SSH returned. An instance-agent command was created and then canceled; it never ran, and it did not change the host. No IAM policy was added. Public ingress and provider spending stayed off. Public release remains **NO-GO** until the external gates and an explicit ingress approval.

## 14. Final private release gate — November 28, 2026, 11:35 PM Central

Private acceptance: **PASS**. Normal reboot recovery: **PASS**. Public release: **NO-GO**. Nothing in this section was committed, pushed, or merged. DNS, the tunnel, and provider spending stayed off.

### Boot fix

`systemd-analyze verify supportpilot-firewall.service ssh.service ssh.socket` exited 0. The loaded unit has `DefaultDependencies=no` and is ordered before `network.target`, `ssh.service`, `ssh.socket`, and `docker.service`. The current boot journal contains no ordering cycle. The file on the VM is byte-for-byte the unit in `deploy/cloud/bootstrap-oci-host.sh`, SHA-256 `04f464c3922cc91f201c1a2c66298a9127478cb64543de2ec325e418d014a88b`. Firewall rules and SSH authentication were not edited.

A serial console connection was active before a normal `systemctl reboot`. The old boot id was `60a398eb-5e8c-4408-8fb4-a9dd50b43b6c`. SSH dropped, then returned on boot id `ec5e2c79-a629-4847-951b-4fe7394778e0`. SSH, the firewall, Docker, and `iscsid` came back active. `sshd -T` still has root login and password authentication disabled. `rpcbind.service` and `rpcbind.socket` are masked. App and database became healthy without a manual start. The original receipt digest and ledger `0|0|0` were unchanged. The console connection was deleted after the check. Ports 80, 443, 111, 5432, 8080, 2375, and 2376 still time out. Port 22 connects.

### Private acceptance

The saved `starter-flex` binding was already expired: one binding row had `expires_at` in the past, and the snapshot would hide that receipt. The database row was kept. `a2-private-smoke.py` now treats that hidden snapshot as an elapsed binding instead of a lost receipt. A fresh run used `pro-waived` / `DEMO-03-ONLY` so the existing `starter-flex` Enterprise receipt was not duplicated and `pro-fee` stayed unused for a later live gate. Turn identifiers were new UUIDs.

Result, logged on the VM as `evidence/private-smoke-final.log` and `evidence/private-smoke-persist.log`: two sessions, seven SSE turns, maximum completion 0.996 seconds, retrieval and escalation assertions passed, at least three tool steps, confirmation required, the other session received 404, replay returned the same receipt, and live voice returned "Live voice is disabled." The immediate second run recovered that session and receipt. Receipt rows are now `starter-flex` (`f1d01b4291b59660a0c03a20f73a7bebf74aad0d5467730593f6698f1ef03b8d`) and `pro-waived` (`d476a701823b7b93b44c1f7650f31dd1e4f09c2cfc670a19868a1582c8edd379`). Ledger stayed `0|0|0`. Paid and live-voice flags stayed 0. No provider key was present.

### Connector findings

No newer official `cloudflared` image exists. Docker Hub `latest`, `2026.11.2`, and the current arm64 digest `sha256:e7aa886b80a70c505d9b1ef4477f9402ef61d832eb89c1c094c2c5e719935f57` are the same image, built 2026-11-23. The image has no shell and no package manager, so the Debian fix cannot be applied inside it. The connector was not started, and the scanner output was not suppressed. Sources checked 2026-11-29: [CVE-2026-107494](https://security-tracker.debian.org/tracker/CVE-2026-107494), [CVE-2026-124709](https://security-tracker.debian.org/tracker/CVE-2026-124709), [CVE-2026-124851](https://security-tracker.debian.org/tracker/CVE-2026-124851), [cloudflared 2026.11.2](https://github.com/cloudflare/cloudflared/releases/tag/2026.11.2).

| Finding | Reachability while unpublished | Fix |
|---|---|---|
| CVE-2026-107494, `libssl3t64` 3.5.9-1~deb13u1 | Outbound QUIC peer can grow memory. The peer would be Cloudflare or an on-path attacker, not an internet listener. | Debian trixie postponed. No fixed package. |
| CVE-2026-124709, same OpenSSL | Debian describes a QUIC server defect. This connector command is an outbound `tunnel run` with no published port. | Debian trixie postponed. No fixed package. |
| CVE-2026-124851, `libzstd1` 1.5.7+dfsg-1 | Decompression of attacker-controlled Zstandard data can disclose a 64 KiB buffer. | Debian trixie security `1.5.7+dfsg-1+deb13u1` (DSA-6657-1, 2026-11-24). Not in this image. |

Recommendation: do not start the connector until an official image contains that libzstd fix, or the operator explicitly accepts these three highs. Rebuilding a private cloudflared would leave the maintained upstream and is not recommended.

### Public authorization request

Do not execute this list until each item is approved. The prepared route is the existing Compose edge profile and `deploy/cloud/nginx.conf.in`.

1. Access. Create one Cloudflare One self-hosted application for `supportpilot.kylebarnette.app`. Allow only the approved operator email by email OTP, with a short session and a default deny. No bypass and no reviewer allow until Gate A/B passes.
2. Tunnel. Create one remotely managed named tunnel. Public hostname `supportpilot.kylebarnette.app` to `http://proxy:8080`, with the HTTP Host header set to that hostname. Enable Protect with Access and the application audience before the connector starts. The origin nginx accepts only source `10.238.247.2`, requires a client address, and strips `Cf-Access-Jwt-Assertion` before the app. The app does not verify the Access JWT, so Access must be enforced on the route.
3. DNS. Point only `supportpilot.kylebarnette.app` at that tunnel. Do not change other names.
4. HTTPS. Cloudflare serves the edge certificate. The origin receives `X-Forwarded-Proto https`. API responses set `Cache-Control: no-store` and disable proxy buffering.
5. Abuse controls. nginx allows 5 requests per second per client address, burst 10, and 8 concurrent API connections. Both limits return 429. The default server name returns 421. OCI still allows inbound TCP 22 only from the operator `/32`.
6. Gate A/B. Follow the unchecked procedures in `HOSTED_ACCEPTANCE.md` from an external Chrome profile: Access OTP, wrong code, cookie flags, second profile isolation, wrong host, and wrong origin. Compare the ledger before and after. Keep `pro-fee` for that gate.
7. Spending. Leave `SUPPORTPILOT_ALLOW_PAID=0`, `SUPPORTPILOT_LIVE_VOICE=0`, the reservation cap at 0, and no provider key. Gate C remains a separate approval.
8. Rollback. `docker compose --profile edge stop tunnel` stops ingress without deleting data. Stopping `proxy`, `app`, and `db` holds the stack. Do not use `down -v`. Revoke the Access session and rotate the tunnel token if the route must be killed. Remove DNS only after that approval.

### Financial status

Re-read at the end of this gate. The free-trial subscription is active through 2026-12-28 23:59:59 UTC. The promotional balance is $300 available of $300. One `supportpilot-prod` instance remains. No new billable resource was created.

### Review package

Uncommitted on `codex/release-engineering-closure` at `78fc92c`: modified `CLOUD_RUNBOOK.md`, `HOSTED_ACCEPTANCE.md`, and `deploy/cloud/compose.yml`; untracked `CURSOR_ENGINEERING_HANDOFF.md`, `OCI_PRIVATE_STAGING.md`, `deploy/cloud/Dockerfile.proxy`, `deploy/cloud/bootstrap-oci-host.sh`, and `deploy/cloud/oci-limits.yml`. The operator smoke script `~/.oci/supportpilot-personal/a2-private-smoke.py` is outside the repository. It is not committed. Submission, publication, and merge stay unauthorized.

## 15. Final security closure and authorization request — November 28, 2026, 11:45 PM Central

Phases 3–5 remain blocked on the approvals in [PUBLIC_RELEASE_AUTHORIZATION.md](PUBLIC_RELEASE_AUTHORIZATION.md). No DNS change, tunnel start, provider spend, commit, push, merge, Loom, or submission email was performed.

### cloudflared reassessment

Pinned image remains `cloudflare/cloudflared@sha256:e7aa886b80a70c505d9b1ef4477f9402ef61d832eb89c1c094c2c5e719935f57` (2026.11.2 arm64). Docker Hub still has no newer release. The image is distroless: no shell, no apt. Scanner findings were not suppressed.

| CVE | Package | Reachability | Mitigation available now |
|---|---|---|---|
| CVE-2026-107494 | `libssl3t64` 3.5.9-1~deb13u1 | OpenSSL QUIC client DoS. Tunnel QUIC is quic-go, not OpenSSL. Package is present in the distroless rootfs. | No Debian trixie fix. Force HTTP/2 so the connector never selects QUIC. |
| CVE-2026-124709 | same | OpenSSL QUIC server memory leak. This connector is an outbound client and has no published port. | No Debian trixie fix. HTTP/2 avoids the QUIC transport. |
| CVE-2026-124851 | `libzstd1` 1.5.7+dfsg-1 | Attacker-controlled Zstandard input can disclose a 64 KiB buffer. | Fixed upstream in Debian `1.5.7+dfsg-1+deb13u1`. No official image yet. A private rebuild would leave the maintained digest and is not recommended. |

Compose now starts the connector with `--protocol http2`. The edge profile was rendered successfully. The tunnel container count remains 0 and `tunnel-token` remains empty.

### Origin Access JWT

Nginx previously stripped `Cf-Access-Jwt-Assertion`. Origin validation is now implemented in source:

- `apps/api/supportpilot/access_jwt.py` verifies RS256 tokens against the team JWKS, audience, issuer, and required claims.
- Production middleware rejects missing or invalid tokens when `SUPPORTPILOT_ACCESS_TEAM_DOMAIN` and `SUPPORTPILOT_ACCESS_AUD` are set. `/api/health` and `/api/ready` stay exempt for in-container probes.
- `deploy/cloud/nginx.conf.in` uses `__ACCESS_JWT__`. Private staging still substitutes `""`. Public activation substitutes `$http_cf_access_jwt_assertion`.
- Dependency: `PyJWT[crypto]`. Local tests: `tests/test_access_jwt.py` and release/health tests, 14 passed.
- The running app digest on the VM is still `b1afba8` without this code. Gate 1 must rebuild and re-smoke before ingress.

### Deployed consistency after this pass

Workspace and VM `compose.yml` both force HTTP/2 and declare the optional Access env vars. VM `nginx.conf` was regenerated for private mode (JWT still stripped) and reloaded; `nginx -t` passed. App/database containers were not rebuilt. Ready status is `ready`. Paid flags remain 0. Tunnel remains absent. `pro-fee` remains unused.

### Review package additions

Also uncommitted or newly changed for review: `apps/api/supportpilot/access_jwt.py`, `apps/api/supportpilot/main.py`, `apps/api/supportpilot/config.py`, `apps/api/pyproject.toml`, `apps/api/uv.lock`, `apps/api/tests/test_access_jwt.py`, `deploy/cloud/nginx.conf.in`, `.env.example`, `REVIEWER_GUIDE.md`, `PUBLIC_RELEASE_AUTHORIZATION.md`, and this section.

### Stop here

Next operator decision is Gate 1 in `PUBLIC_RELEASE_AUTHORIZATION.md`. Until that approval, leave DNS, Access, the connector, and provider spending untouched.
