# SupportPilot OCI private staging record

This is the private-staging history. The currently running operator-only environment and open release checks are recorded in the [final release audit](FINAL_RELEASE_AUDIT.md).

Authorized scope covers the personal OCI VM, secure networking, host setup and zero-provider private staging. This record tracks the authorized handoff, next console action, and checks required before calling the VM ready. Use [CLOUD_RUNBOOK.md](CLOUD_RUNBOOK.md) for build, transfer, DB startup, recovery and the gated edge procedure. Keep Cloudflare routes, DNS and the tunnel inactive during this phase.

**November 28, 2026 Central update.** The A1 capacity hold below is historical. One personal `VM.Standard.A2.Flex` named `supportpilot-prod` is in `us-chicago-1` AD-1. Read [CURSOR_ENGINEERING_HANDOFF.md](CURSOR_ENGINEERING_HANDOFF.md) before launching, rebuilding, or opening ingress. Workspace `deploy/cloud/oci-limits.yml` is now the same 1 OCPU share file the VM was using. Do not restore the retired two-OCPU overlay. SSH was restored from the serial console, then proved again by a normal reboot. The private gate passed. DNS, Access, and the tunnel remain unauthorized. The engineering handoff has the evidence.

## Observed status

| Check | Evidence |
|---|---|
| Runtime | `b1afba8ba12f463d01f1db1c0d87fcfba78377b3`, tree `bb63bad1c8cbc836a0824f3ca8bc43d28eafe018`, verified against GitHub. |
| Operational handoff | `ef9dc9fb5c69d124cd35f0f6d67bc105342620a6` pushed by fast-forward to `origin/codex/release-engineering-closure`. All five hosted CI jobs passed on that SHA. [Exact handoff CI](https://github.com/KTBarnette/SupportPilot/actions/runs/46217635748) |
| OCI authentication | Operator confirmed activation and personally completed browser sign-in. CLI 3.93.0 validated the isolated `SUPPORTPILOT_PERSONAL` session and reported Chicago (`us-chicago-1`) as the personal tenancy home region, READY. IAM region/domain, Compute image, Limits and exact-shape capacity reports succeeded. Existing unrelated CLI credentials were outside this workflow. |
| Allowance and platform image | Regional A1 quota queries report zero used OCPUs and RAM. Boot/block quota reads reported zero used in all three domains. Current published Always Free entitlement is 1,500 A1 OCPU-hours, 9,000 GB-hours and 200 GB combined boot/block capacity. The proposed 2 OCPUs, 12 GB and 50 GB fit within that entitlement. OCI lists official Canonical Ubuntu 24.04 AArch64 images. General trial quota is larger and does not define Always Free. |
| A1 capacity | Two reports for the requested 2 OCPU / 12 GB A1 shape returned `OUT_OF_HOST_CAPACITY` in each of AD-1, AD-2 and AD-3. Zero instance launch attempts. Dedicated VCN and VM name lookups returned no match. No resources were created. |
| Provisioning, costs and exposure | No network or VM resources created in this phase. $0 incurred by this work. No authorized VM exists to test from this session, so there is no measured port inventory. |
| Private staging | Pending VM, SSH, container builds and scans. No provider usage authorized or incurred. |
| Local follow-up only | Host bootstrap, resource override and this record are local files. Bash syntax and daemon-free Compose rendering passed with synthetic settings for both profiles. nftables, SSH hardening, patching and restart behavior remain untested on Ubuntu. |

## Personal tenancy activation gate

The operator confirmed a personal Free Tier / Free Trial account with an active $0 commitment and received Oracle’s setup-complete email. The separate CLI session confirmed Chicago as the home region. This clears activation and authentication. Capacity is the active blocker.

The isolated config directory `~/.oci/supportpilot-personal` is mode 0700. The config, session key and token are mode 0600. This section records the authentication procedure for a future fresh session. Read **Profile → Tenancy → Home Region** and use the actual region and personal tenancy name in the official browser flow. Enter credentials or MFA solely in Oracle’s sign-in UI. The operator approved this workstation’s current IPv4 as the sole SSH source. A dedicated local public key is available in the isolated directory.

```sh
oci session authenticate \
  --config-location "$HOME/.oci/supportpilot-personal/config" \
  --profile-name SUPPORTPILOT_PERSONAL \
  --region "$personal_home_region" \
  --tenancy-name "$personal_tenancy_name"
oci session validate \
  --config-file "$HOME/.oci/supportpilot-personal/config" \
  --profile SUPPORTPILOT_PERSONAL --auth security_token
oci iam region-subscription list \
  --config-file "$HOME/.oci/supportpilot-personal/config" \
  --profile SUPPORTPILOT_PERSONAL --auth security_token \
  --query 'data[?"is-home-region"].{"Home region":"region-name",Status:status}'
```

Supply the region and tenancy name in the operator's local shell. Confirm the personal profile and home region, then verify Always Free A1 and boot storage headroom in the console or CLI. Keep the 2 OCPU / 12 GB / 50 GB target and two-attempt limit. Trial credits are excluded from the eligibility decision. [Oracle setup completion](https://docs.oracle.com/en-us/iaas/Content/GSG/Tasks/buysubscription.htm#verify-that-your-services-are-ready) · [CLI session authentication](https://docs.oracle.com/en-us/iaas/Content/API/SDKDocs/clitoken.htm)

## Console path after tenancy confirmation

1. **Confirm allowance and compartment.** In the personal tenancy select **Chicago** and open **Governance & Administration → Limits, Quotas and Usage** and **Billing & Cost Management → Cost Analysis**. Record available A1 cores/RAM and 50 GB boot allowance across the tenancy. Verify eligible standard boot settings and ephemeral public IPv4 in the launch summary. If the account is billed, verify every SKU fits the applicable Free Tier allowance. Obtain an approved compartment name; if the CLI cannot act in it, use the console with the operator. Use only the chosen compartment.
2. **Create the isolated network.** In **Networking → Virtual Cloud Networks → Create VCN**, choose manual creation and a nonoverlapping private CIDR. Create a dedicated internet gateway, a route table with `0.0.0.0/0` → that gateway, and a public regional subnet on that route table. Choose its own security list with **no ingress rules** and stateful necessary egress. Do not use a wizard that adds a NAT gateway or leaves broad SSH in the default list. Do not attach the VCN's permissive default list to this subnet.
3. **Create the SSH-only NSG.** Add one stateful inbound rule for TCP destination port 22 from the operator-confirmed current public IPv4 `/32`. Require no inbound 80, 443, 5432, 8080, 3000, Docker TCP 2375/2376, Redis or broad ICMP rules. OCI rules are additive. Review both subnet security lists and all VNIC NSGs. For the dedicated stack allow necessary egress for DNS, NTP, package/registry HTTPS and later authorized Cloudflare port 7844. Do not start a connector or call the provider to verify egress.
4. **Launch.** In **Compute → Instances → Create instance**, use the verified Always Free-labeled Ubuntu 24.04 ARM64 image, `VM.Standard.A1.Flex`, 2 OCPUs, 12 GB, encrypted 50 GB boot volume, ephemeral IPv4 only, and only the approved public SSH key. Prefer IMDSv2-only if supported by the selected platform image. Attach the dedicated subnet and SSH NSG and confirm the expected zero-charge configuration before creating. On a capacity result try one alternate eligible domain if within 30 minutes. Stop after two attempts or the time limit. Unverified AWS credits do not authorize an AWS launch.
5. **Verify SSH before hardening.** Obtain the SSH host fingerprint from the instance console via a trusted mechanism. Use a dedicated local known-hosts file and public-key-only SSH. Confirm two independent TCP connections from the approved source, with multiplexing disabled, and verify sudo works. Keep the first SSH session open while making changes. Confirm `SSH_CONNECTION` reports the authorized peer before invoking the host script. Test a new connection afterward and before closing either working session.

Official references for the selected design. [OCI launch](https://docs.oracle.com/en-us/iaas/Content/Compute/Tasks/launchinginstance.htm) · [OCI network](https://www.oracle.com/cloud/networking/virtual-cloud-network/faq/) · [OCI terms](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm)

## Host bootstrap and deployment

From the new Ubuntu 24.04 ARM64 VM, copy only the reviewed bootstrap and CPU/memory override from the operator checkout. Record their SHA-256 checksums alongside the separately pinned runtime SHA and handoff SHA. Verify the transferred files before use. The script requires root via sudo, the original SSH connection metadata and the operator-approved IPv4.

```sh
sudo --preserve-env=SSH_CONNECTION bash bootstrap-oci-host.sh "$operator_ipv4"
sudo systemctl is-enabled supportpilot-firewall.service apt-daily-upgrade.timer
sudo nft list table inet supportpilot_guard
sudo sshd -t
timedatectl show -p NTP -p NTPSynchronized
sudo ss -lntup
```

This bootstrap preserves OCI's platform firewall. Its own persistent nftables table drops unsolicited input and forwarding entering the uplink, with SSH allowed only from the operator address, plus local handling for loopback, established replies and DHCP. Keep OCI's outbound iSCSI and metadata path rules intact. Ubuntu's OCI image uses `netfilter-persistent`; installing UFW can remove required platform tooling. The stack still requires zero Docker host port bindings. [Ubuntu OCI firewall note](https://documentation.ubuntu.com/release-notes/24.04/) · [OCI boot rules](https://docs.oracle.com/en-us/iaas/Content/Compute/References/images.htm) · [Docker and firewalls](https://docs.docker.com/engine/network/packet-filtering-firewalls/)

Follow runbook steps 2–4 for Docker apt signing, pinned source, image scan/approval and independent app, DB and proxy. Retain the existing sudo boundary and verify `getent group docker` has no interactive users. Check Docker listens only on its local socket, public publishing stays empty, and only the internal database network carries Postgres. The app container stays non-root with dropped capabilities and no mounts or device exposure.

Keep the staging directory mode 0700, workload secrets 0600, and database/receipt state in the named volume. Add the reviewed resource override as the last Compose file for private staging:

```sh
dc() {
  sudo docker compose -p supportpilot-cloud --env-file review.env \
    -f compose.yml -f oci-limits.yml "$@"
}
dc config --quiet
dc up -d --no-build --wait --wait-timeout 180 db app proxy
dc ps
sudo docker stats --no-stream $(dc ps -q)
df -h /
sudo journalctl --disk-usage
```

Initial caps are for the specified OCI sizing and remain unmeasured. Record actual host/container CPU, RAM, DB disk and image storage at idle, after a smoke, and after reboot. Log rotation uses Docker's local driver and host journald limits. Avoid auto-activating any tunnel Docker service or configuring a TCP Docker API.

A local operator can reach the app for an offline browser smoke through a separately opened SSH local forward bound only to client loopback and targeting the app container's private address on the VM. Preserve canonical origin and Secure cookies by using a short-lived local HTTPS reverse proxy and local hostname resolution on the validation client only. Use a certificate trusted only within that test context. Alternatively apply synthetic HTTP/API probes from inside the VM with the matching Host and Origin and a protected local cookie jar, followed by the isolated NGINX fixture. Clear any temporary local forwarding/overrides and keep stage results distinct from public HTTPS acceptance.

## Verification before readiness

- Compare the OCI route, subnet security list, VNIC NSG, VM shape, OS/image, attached volume and billing summary to the approved plan. Record only nonsecret findings. Probe TCP 22, 80, 443, 3000, 5432, 6379, 8080, 2375 and 2376 from the operator network against the single authorized VM. Verify TCP 22 fails from a separate unapproved source if one is safely available. Require key login, non-root SSH, no password auth, and denied non-SSH ports. Supplement with `ss -lntup`, `nft list table` and container port-binding inspection.
- Capture exact current Trivy results, running app/DB/proxy image identities and resource use. Require healthy app and DB, successful migration and pgvector checks, no provider key, paid flags zero and ledger `0|0|0`.
- Run a synthetic stream, admitted vs anonymous requests, a grounded policy and escalation, a scoped quote, one explicit confirmation and replay. Save the receipt/history evidence without cookies or secrets. Restart app/DB then reboot the VM while edge is off. On reconnect check firewall service/rules, key-only login, Docker and restart policies, same volume, same receipt and zero ledger.
- Retain a protected logical `pg_dump -Fc` and verify listing, checksum, authorized encrypted off-instance copy and a disposable restore. If firewall validation fails, keep the original session open and use OCI console recovery as needed. Disable the dedicated firewall service and delete only its `inet supportpilot_guard` table to roll back while OCI SSH-only rules remain. Restart only reviewed images with compatible migration history.
- OCI reclamation and single-VM loss remain availability risks. Track CPU, RAM, disk, boot and billing manually via VM and OCI dashboards and keep a recovery owner and current off-instance backup. Keep the cloud staging gate closed if there is an uncovered charge or security discrepancy.

## Capacity disposition

**NO-GO for OCI launch while the latest reports show all three domains out of capacity.** No VM exists for SSH, firewall, port, image scan, storage, health or utilization verification. No Cloudflare changes or provider calls occurred. Use the [read-only AWS fallback preflight](CLOUD_RUNBOOK.md#verify-aws-fallback-eligibility-without-provisioning) if the review window cannot wait for A1 capacity. Account credit coverage and separate AWS authorization are both pending. [OCI host capacity reports](https://docs.oracle.com/en-us/iaas/Content/Compute/known-issues.htm#out-of-host-capacity-error-when-creating-compute-instances)

## Bounded alternative-shape assessment

November 28, 2026 Central. Used CLI 3.93.0 and the personal security-token profile in Chicago. Sent one capacity report batch per domain for the five A1 shapes, with no requested fault domain. Checked the tenancy's alternate shape list and exact 1 OCPU / 8 GB capacity once per domain. No launch, resource creation, registry publication, CI dispatch, provider call or ingress change occurred. [OCI capacity reports](https://docs.oracle.com/en-us/iaas/Content/Compute/known-issues.htm#out-of-host-capacity-error-when-creating-compute-instances)

| A1 OCPU / RAM | AD-1 | AD-2 | AD-3 | OCPU-hours / GB-hours at 744 hours | Runtime disposition |
|---|---|---|---|---|---|
| 2 / 12 GB | OUT_OF_HOST_CAPACITY | OUT_OF_HOST_CAPACITY | OUT_OF_HOST_CAPACITY | 1,488 / 8,928 | Preferred. Largest runway for a source build and concurrent review. Runtime resource usage still unmeasured. |
| 2 / 8 GB | OUT_OF_HOST_CAPACITY | OUT_OF_HOST_CAPACITY | OUT_OF_HOST_CAPACITY | 1,488 / 5,952 | Best smaller candidate. Same CPU. Prefer prebuilt images or sequential builds while the app is stopped. |
| 1 / 8 GB | OUT_OF_HOST_CAPACITY | OUT_OF_HOST_CAPACITY | OUT_OF_HOST_CAPACITY | 744 / 5,952 | Conditional. Prebuild and verify under one-core contention. |
| 1 / 6 GB | OUT_OF_HOST_CAPACITY | OUT_OF_HOST_CAPACITY | OUT_OF_HOST_CAPACITY | 744 / 4,464 | Plausible for controlled testing with prebuilt images. Reliability unproven. |
| 1 / 4 GB | OUT_OF_HOST_CAPACITY | OUT_OF_HOST_CAPACITY | OUT_OF_HOST_CAPACITY | 744 / 2,976 | Hold for reviewer use until a tighter memory profile passes. The proposed 6 GB envelope leaves little host and I/O headroom here. |

These shapes fit the free-tenancy limits of 1,500 A1 OCPU-hours, 9,000 GB-hours and 200 GB combined boot/block capacity (50 GB planned), given verified headroom at launch. Standard E2.1.Micro has 1 GB and 1/8 OCPU, below the planning floor for the existing stack. Idle Always Free instances may be reclaimed. Retain an encrypted recovery copy. [Always Free limits](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm)

### Single-core staging plan

- The pinned image already compiles Next.js as a static export and serves it from the FastAPI/Uvicorn container. There is no runtime Node build or Next.js process. Keep the single worker/replica. The application’s voice slot and stream limits are process-local. Adding workers on one core duplicates resources and changes those limits.
- Prebuild the exact app and PostgreSQL/pgvector Dockerfiles. The build runs Node dependency installation and static export, Python dependency installation and pgvector compilation, while the final images need only the generated and production assets. Historical ARM64 and AMD64 builds exist, but the available tar files are runtime filesystem exports and lack a verified deployable image manifest. Avoid building on the constrained target while staging is active.
- The repository is private and its only current workflow is CI. The Actions artifact list is empty and GHCR package enumeration returned 403 for the current credential. For an approved build, use a native `ubuntu-24.04-arm` private runner after checking account allowance. Build from `b1afba8`, label the source SHA, scan, attest or record provenance, then publish privately with approved `packages:write` or transfer a verified OCI/Docker image archive from an approved build environment. Verify each manifest and architecture before deployment. Pin GHCR by digest after an authorized `read:packages` pull, then remove the registry credential from the VM. No private runner minutes or registry publication were initiated. [GitHub ARM runners](https://docs.github.com/en/actions/reference/runners/github-hosted-runners) · [GHCR](https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry) · [GitHub billing](https://docs.github.com/en/billing/concepts/product-billing/github-packages)
- Proposed 6 GB envelope is app 1,536 MiB, DB 1,536 MiB, NGINX 128 MiB and optional tunnel 192 MiB. Start with relative CPU shares 1024/768/256/128 without adding hard CPU caps, because any one service should be able to use a full idle core. The existing two-OCPU override caps app/DB CPU separately and has a 3 GiB DB ceiling. Do not layer it over the smaller envelope. Start PostgreSQL conservatively with `shared_buffers=128MB`, `work_mem=4MB` and `maintenance_work_mem=64MB`. Confirm actual settings with `SHOW` and measure per-query work memory. Keep connection limits aligned with the app’s 32 async DB slots and operational headroom. [PostgreSQL 17 memory](https://www.postgresql.org/docs/17/runtime-config-resource.html)
- **Validation limit.** A temporary Compose overlay rendered both profiles with 3,200 MiB private and 3,392 MiB edge ceilings, no published ports, private DB and paid mode disabled. These are ceilings and config results. No cloud memory, latency, CPU or voice measurements exist. Aim initially for one or two active reviewer sessions and only one voice connection, the current application limit. First test two independent synthetic sessions, sustained SSE, voice-like synthetic traffic, a tool/receipt flow, restart and persistence with a zero ledger. Record CPU throttling, memory headroom, OOM/restarts, SSE gaps and readiness. Require both sessions to stay responsive with the same outcomes as the existing fixtures. Actual speaker interruption and externally hosted access still require separately authorized checks. Do not declare one-core reliability until this evidence exists.

### Temporary promotional alternatives

For the exact 1 OCPU / 8 GB shapes, `VM.Standard.A2.Flex` (ARM64) and `VM.Standard.E5.Flex` (AMD64) each reported AVAILABLE in all three Chicago domains. Official Ubuntu 24.04 platform images returned for each. A4.Flex, E4.Flex and E6.Flex were absent from the tenant's per-domain shape lists. An A2 OCPU provides two cores, preserving the ARM image path. E5 provides two x86 vCPUs and has historically built application/DB images for its architecture, but requires an AMD64-reviewed host bootstrap and compatible artifacts. [OCI shapes](https://docs.oracle.com/en-us/iaas/Content/Compute/References/computeshapes.htm)

Read-only Organizations and OneSubscription summaries confirmed an active subscription ending **December 28, 2026 at 23:59:59 UTC** (5:59:59 PM Central). The detail endpoints returned HTTP 404, including `NotAuthorizedOrNotFound`. The true promotion balance, SKU eligibility and exact promotional expiration must be confirmed in the personal OCI Console **Cost analysis** promotion card. A subscription end date is context, and the $0 commitment does not prove available credits. Do not budget from the advertised headline credit amount. [Oracle credit balance](https://docs.oracle.com/en-us/iaas/Content/GSG/Tasks/signingup_topic-Monitor_Credit_Balance.htm)

USD estimate for continuous runtime. Rates are A2 $0.014/OCPU-hour plus $0.002/GB-hour, E5 $0.030/OCPU-hour plus $0.002/GB-hour. Gross includes a 50 GB balanced boot volume at $0.0425/GB-month before any Always Free storage allowance, using a 30-day month for estimation. Network modeled at $0 for one OCI ephemeral IPv4, VCN/internet gateway and transfer within allowance. No load balancer, NAT service, snapshots, paid registry or AI usage. Confirm the exact tenancy rate card and every launch SKU. [Oracle USD price list](https://www.oracle.com/ba/a/ocom/docs/corporate/pricing/oracle-paas-and-iaas-global-price-list.pdf) · [VCN terms](https://www.oracle.com/cloud/networking/virtual-cloud-network/faq/) · [OCI allowances](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm)

| Shape / duration | Compute | Gross boot | Gross network | Gross total | Est. credit draw if boot volume is Always Free | Est. out of pocket |
|---|---:|---:|---:|---:|---:|---|
| A2 / 7 days | $5.04 | $0.50 | $0.00 | $5.54 | $5.04 | $0 only with confirmed coverage |
| A2 / 14 days | $10.08 | $0.99 | $0.00 | $11.07 | $10.08 | $0 only with confirmed coverage |
| A2 / 30 days | $21.60 | $2.13 | $0.00 | $23.73 | $21.60 | $0 only with confirmed coverage |
| E5 / 7 days | $7.73 | $0.50 | $0.00 | $8.22 | $7.73 | $0 only with confirmed coverage |
| E5 / 14 days | $15.46 | $0.99 | $0.00 | $16.45 | $15.46 | $0 only with confirmed coverage |
| E5 / 30 days | $33.12 | $2.13 | $0.00 | $35.25 | $33.12 | $0 only with confirmed coverage |

Totals use unrounded components. If storage does not qualify, the gross total is the required credit coverage. The later A2 authorization is conditional on verified promotional coverage. A 30-day scenario is a cost comparison and may not fit the remaining trial. Reserve teardown time, and keep a separately recoverable backup before the promotion expires or the credits run out. Oracle may reclaim trial-funded resources. [Trial expiration](https://docs.oracle.com/en-us/iaas/Content/GSG/Tasks/signingup_topic-What_Happens_When_the_Promotion_Expires.htm)

**Decision at capacity review.** All five A1 sizes lacked capacity. Keep 2/12 A1 first for eventual Always Free migration, followed by 2/8 A1. Single-core A1 requires performance proof. See the subsequent A2 approval and credit gate below.

### Approved 21-day A2 deployment and coverage gate

The operator approved one Chicago `VM.Standard.A2.Flex`, 1 OCPU / 8 GB, 50 GB encrypted balanced boot, official Canonical Ubuntu 24.04 ARM64. Infrastructure limit is **$25 gross and $0 out of pocket**. Fresh reconciliation found no local A1 launch/capacity process, no nonterminated A1 or SupportPilot instance, no SupportPilot VCN and no outstanding Compute launch work request in the accessible active personal compartments (root only). No cancellation or resource cleanup was needed.

21 continuous days (504 hours) estimate **$15.12 compute**, **$1.49 gross boot volume**, and **$0 modeled networking** with one ephemeral public IPv4, no paid gateway and transfer within allowance. Total **$16.61 gross**. With two additional days for backup and teardown the gross estimate is **$18.19**. These are list-price estimates, before taxes or unrelated usage. Require sufficient applicable credit for all actual line items and keep the plan at $0 out of pocket. Verify the genuine promotion expiration covers the review and cleanup. The current subscription ends **December 28, 2026 at 5:59:59 PM Central**. Promotion balance and exact expiration are still unverified. The trial banner and $0 subscription commitment do not verify that balance. [Oracle credit balance](https://docs.oracle.com/en-us/iaas/Content/GSG/Tasks/signingup_topic-Monitor_Credit_Balance.htm) · [A2 pricing](https://blogs.oracle.com/cloud-infrastructure/introducing-oci-ampere-a2-arm-cloud-compute)

Once those fields are verified, record the actual planned end date, budget and responsible operator. Recheck capacity, duplicates and recent launch requests, then use the existing private launch and hardening procedure with the approved A2 shape. Use one launch and reconcile any uncertain return against OCI before taking another action. Keep the dedicated SSH key and only the operator-approved IPv4 /32. Do not provision a paid gateway, add public service ingress or start the tunnel. Build the pinned ARM64 images sequentially while the app is stopped, then scan and validate their IDs and the boot/migrations/seed. Use the private staging profile, confirm database port isolation and the zero-provider ledger, then check restarts, reboot and two parallel synthetic reviewer sessions. Verify operators see separate histories and advancing SSE events. Record `docker stats`, disk use, CPU saturation, restarts, memory pressure, latency and SSE gaps. Leave real mic/audio and external HTTPS acceptance gated.

### Backup and migration to Always Free A1

1. During A2 staging, create a mode-0600 PostgreSQL custom-format logical dump. Record the dump checksum, pinned app SHA, image digests, PostgreSQL/pgvector versions, migration state and ledger snapshot. Use encrypted off-instance storage approved for this project and verify a restore into a disposable database. Preserve the budget ledger and receipts. Keep keys out of logs and backups intended for review.
2. Recheck home-region A1 capacity at a deliberate handoff point. Prefer 2 OCPU / 12 GB and then 2 / 8 GB. A single-core alternative requires its private acceptance and concurrency checks before migration. Verify boot storage headroom for overlap and obtain the applicable launch authorization. Build or load the same verified ARM64 artifacts and keep the destination private.
3. Put the source into a short quiet window, take a final logical dump and restore into a fresh A1 database with compatible PostgreSQL and pgvector before starting normal app writers. Verify migration checksums, active policy/catalog, receipt IDs, previous session isolation and unchanged reservation totals. Repeat private health, SSH, restore and restart checks.
4. If external ingress is separately authorized at that time, approve the edge cutover and repeat hosted gates. Keep an encrypted, tested recovery copy and an agreed rollback window. End the A2 deployment and any metered attached resources before the covered window closes, with explicit authorization where teardown is destructive. Verify final OCI inventory and billing. Do not depend on a promotional grace period for continuity. [Oracle expiration and reclamation](https://docs.oracle.com/en-us/iaas/Content/GSG/Tasks/signingup_topic-What_Happens_When_the_Promotion_Expires.htm)

## Cursor continuation — November 28, 2026 Central

Codex stopped after `private-stage-retest.log` at 2026-11-29 04:09 UTC. Cursor reconnected to the same VM, did not create another instance, and continued private acceptance. The rebuilt proxy is `supportpilot-cloud-proxy:b1afba8-nginx1.31.10-apk` (`sha256:8d428388da9c8415605e40784b3e128e9d3d660c167dc233175faf9ac4c3da3c`). Trivy 0.76.2 reported no vulnerabilities and no secrets in that image. The app and database images were left unchanged. The tunnel token is still empty and the connector is not running. An encrypted logical backup at `~/.oci/supportpilot-personal/backups/supportpilot-a2-20261129T043029Z.pgdump.fernet` restored in a disposable database with one receipt, ledger `0|0|0`, and pgvector 0.8.7. The same receipt digest survived a host reboot. Public release remains NO-GO until the operator approves DNS, Access, and the tunnel. Details and the next safe command are in [CURSOR_ENGINEERING_HANDOFF.md](CURSOR_ENGINEERING_HANDOFF.md).
