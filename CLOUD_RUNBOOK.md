# SupportPilot cloud deployment runbook

For the existing SupportPilot A2 deployment use the [final operator plan](FINAL_RELEASE_AUDIT.md) and [Gate 1 record](GATE1_RESULTS.md). The provisioning sections below preserve the earlier alternatives. Operator execution starts with the [decision and eligibility checks](CLOUD_DECISION.md). Use an independent personal cloud tenancy. Provisioning, expenses, DNS/ingress, live provider usage, reviewer invitations and final publication each require explicit authorization. Until then, use only the local configuration checks. The proposed hostname is `supportpilot.kylebarnette.app`. Use an approved exact DNS hostname and canonical HTTPS origin throughout.

## 1. Verify account, capacity and spend

1. Sign in to the operator's personal Oracle Cloud tenancy. If absent, the operator may create a personal Free Tier account after approving signup and card verification. In **Tenancy details**, record its home region and Free Tier status. In **Billing & Cost Management → Cost Analysis**, **Limits, Quotas and Usage** and **Compute → Instances**, confirm existing OCPU/GB-hour use, combined boot/block use, outbound/network terms and address costs. Confirm headroom for 2 OCPU, 12 GB, a 50 GB standard boot volume and an approved backup. Record the approved review window, $0 infrastructure ceiling, usage snapshot and owner. Stop if eligibility or quote is unclear. [OCI free tier](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier.htm) · [OCI limits](https://docs.oracle.com/en-us/iaas/Content/General/Concepts/servicelimits.htm)
2. With explicit provisioning approval, use **Compute → Instances → Create instance** in the home region. Select a supported Ubuntu 24.04 LTS ARM64 image labeled Always Free Eligible, **VM.Standard.A1.Flex**, 2 OCPUs and 12 GB. Select a 50 GB encrypted boot volume with eligible performance, with the preserve-on-termination option checked if available. Choose a public subnet with an internet gateway and the account-verified eligible ephemeral public IP for egress and administration. Remove broad inbound rules from the dedicated subnet/security lists or use a dedicated subnet with restrictive rules. Allow TCP 22 only from an approved operator source CIDR. Leave 80, 443, 8080 and 5432 closed. Allow DNS and required outbound HTTPS plus TCP/UDP 7844 to Cloudflare according to its firewall guidance. Supply the operator SSH public key. Review the console summary and provision only within the approved envelope. Expect **Running**, ARM64 and the agreed volume. On capacity error, try one other eligible availability domain or use the [fallback](#independent-aws-fallback). Stop on an unexpected priced SKU or quota warning. [OCI instance launch](https://docs.oracle.com/en-us/iaas/Content/Compute/Tasks/launchinginstance.htm) · [Tunnel outbound ports](https://developers.cloudflare.com/tunnel/configuration/)
3. Preflight Cloudflare separately. Confirm control of the intended zone, available free Access seats, an operator email eligible for OTP, and a reviewer roster if known. No account, route or DNS modification occurs during preflight. If Cloudflare cannot protect the exact hostname, stop before ingress and obtain a decision on an equivalent approved HTTPS edge. A temporary quick tunnel does not satisfy this runbook.

## 2. Prepare the Ubuntu host

Connect using the Ubuntu image's `ubuntu` user, the VM address and the verified SSH host key. On the new dedicated VM, install Docker from the official Ubuntu repository. This installation is part of the approved cloud staging action.

```sh
uname -m
free -h
df -h /
sudo apt-get update
sudo apt-get install -y ca-certificates curl openssl git
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
. /etc/os-release
printf 'Types: deb\nURIs: https://download.docker.com/linux/ubuntu\nSuites: %s\nComponents: stable\nArchitectures: %s\nSigned-By: /etc/apt/keyrings/docker.asc\n' \
  "${UBUNTU_CODENAME:-$VERSION_CODENAME}" "$(dpkg --print-architecture)" |
  sudo tee /etc/apt/sources.list.d/docker.sources >/dev/null
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo systemctl enable --now docker
sudo docker info --format '{{.OSType}} {{.Architecture}}'
sudo docker compose version
```

Expect `aarch64`, Linux Docker and Compose v2.24.4 or later. If apt fails, check the distribution codename, DNS and official repository signature. Keep Docker root access limited to the operator via sudo. Review security updates and reboot a new host before staging if required. Confirm `sudo ss -lnt` and the cloud NSG/security lists expose only approved SSH. [Docker Engine installation](https://docs.docker.com/engine/install/ubuntu/)

## 3. Transfer the verified release and build images

From the authorized operator checkout, verify the exact runtime and separately approved closure documentation SHA. Set `ops_sha` to that full SHA and `cloud_ssh` to the approved SSH destination. Create the bundle outside the source tree. Keep the GitHub credential on the operator machine.

```sh
set -euo pipefail
umask 077
runtime_sha=b1afba8ba12f463d01f1db1c0d87fcfba78377b3
test "$(git rev-parse "$runtime_sha^{tree}")" = bb63bad1c8cbc836a0824f3ca8bc43d28eafe018
git cat-file -e "$ops_sha:deploy/cloud/compose.yml"
bundle_dir=$(mktemp -d)
git archive --format=tar "$runtime_sha" | gzip > "$bundle_dir/runtime.tar.gz"
git archive --format=tar "$ops_sha" deploy/cloud | gzip > "$bundle_dir/ops.tar.gz"
printf '%s\n%s\n' "$runtime_sha" "$ops_sha" > "$bundle_dir/git-shas"
(cd "$bundle_dir" && shasum -a 256 runtime.tar.gz ops.tar.gz git-shas > SHA256SUMS)
ssh "$cloud_ssh" 'umask 077; mkdir -m 700 "$HOME/supportpilot-release"'
scp "$bundle_dir/"* "$cloud_ssh:supportpilot-release/"
```

On the VM:

```sh
set -euo pipefail
umask 077
cd "$HOME/supportpilot-release"
sha256sum -c SHA256SUMS
runtime_sha=$(sed -n '1p' git-shas)
test "$runtime_sha" = b1afba8ba12f463d01f1db1c0d87fcfba78377b3
mkdir runtime
(umask 022; tar -xzf runtime.tar.gz -C runtime)
tar -xzf ops.tar.gz
sudo docker build --label "org.opencontainers.image.revision=$runtime_sha" \
  -t supportpilot-cloud-app:b1afba8 -f runtime/Dockerfile runtime
sudo docker build --label "org.opencontainers.image.revision=$runtime_sha" \
  -t supportpilot-cloud-db:b1afba8 -f runtime/Dockerfile.postgres runtime
cd deploy/cloud
for image in $(awk '/image: (nginx|cloudflare\/cloudflared)@sha256:/ {print $2}' compose.yml); do
  sudo docker pull "$image"
done
sudo docker build -t supportpilot-cloud-proxy:b1afba8-nginx1.31.10-apk -f Dockerfile.proxy .
```

Expect all checksum checks OK and successful native builds. Build the proxy from `Dockerfile.proxy` before starting Compose. That recipe pulls current official `nginx` 1.31.10 Alpine and applies `apk upgrade`. Do not deploy the May 13, 2026 digest `nginx@sha256:dc48b7a872a79fb541ba5081d320b11b549231bc63ba465a7495afaa7d2ebcb8`. The November 29, 2026 rebuild image ID is `sha256:8d428388da9c8415605e40784b3e128e9d3d660c167dc233175faf9ac4c3da3c`. The staging directory stays private. Extract tracked runtime files with umask 022 so Docker preserves read access for UID 10001 inside the app image. Verify installed or scanned artifacts through the approved scanner, for example `trivy image --scanners vuln --format json --output app-trivy.json supportpilot-cloud-app:b1afba8` and equivalent commands for DB, NGINX and cloudflared. Record scanner version and database time privately. Record, review and approve exact source SHA, platform, local image ID, `RepoDigests` where present, and scan comparison before exposure. Run `sudo docker image inspect --format '{{.Id}} {{.Os}}/{{.Architecture}} {{json .RepoDigests}} {{index .Config.Labels "org.opencontainers.image.revision"}}' IMAGE` for each exact reference. A source rebuild can differ because of OS package updates. Stop on architecture mismatch, failed scans or unresolved changes in findings. The [independent disposition](https://github.com/KTBarnette/SupportPilot/blob/27906509228ccf1dfc99cafbe276b0f5b4d3ef9f/docs/release-review/FINAL_SECURITY_DISPOSITION.md) covers only the inspected artifacts and conditions.

**Optional approved artifact pull.** For an authorized private GHCR package use a read-only token entered with `read -rsp 'GHCR token: ' ghcr_token`, then `printf '%s' "$ghcr_token" | sudo docker login ghcr.io -u "$ghcr_user" --password-stdin` and `unset ghcr_token`. Pull each verified `ghcr.io/…@sha256:…` manifest (operator supplies exact references), verify platform/manifest/ID, then `sudo docker logout ghcr.io`. Set the Compose image variables to those digest references. Confirm the approved source-to-image mapping. Build from source if no authorized reference exists. [GHCR authentication](https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry)

## 4. Configure and start private zero-spend staging

From `deploy/cloud` on the VM, verify `10.238.247.0/28` does not overlap existing routes or Docker networks with `ip route` and `sudo docker network inspect $(sudo docker network ls -q) --format '{{.Name}} {{range .IPAM.Config}}{{.Subnet}} {{end}}'`. On overlap choose a free private /28 and change subnet and connector/proxy addresses consistently in Compose, NGINX and the ingress fixture. Set `review_host` to the actual approved lower-case hostname before running:

```sh
set -euo pipefail
umask 077
printf '%s\n' "$review_host" | grep -Eq '^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$'
test ! -e review.env
review_db_password=$(openssl rand -hex 32)
{
  printf 'REVIEW_HOST=%s\n' "$review_host"
  printf 'REVIEW_APP_IMAGE=supportpilot-cloud-app:b1afba8\nREVIEW_DB_IMAGE=supportpilot-cloud-db:b1afba8\n'
  printf 'REVIEW_DB_PASSWORD=%s\n' "$review_db_password"
  printf 'REVIEW_DATABASE_URL=postgresql://supportpilot_review:%s@postgres.railway.internal/supportpilot\n' "$review_db_password"
  printf 'REVIEW_APP_CODE=%s\n' "$(openssl rand -hex 32)"
} > review.env
unset review_db_password
# Private staging strips Access JWTs. Before public ingress, rebuild nginx.conf with
# ACCESS_JWT='$http_cf_access_jwt_assertion' and set SUPPORTPILOT_ACCESS_* in review.env.
ACCESS_JWT=${ACCESS_JWT:-'""'}
sed -e "s/__REVIEW_HOST__/$review_host/g" -e "s|__ACCESS_JWT__|$ACCESS_JWT|g" nginx.conf.in > nginx.conf
test -e tunnel-token || install -m 0600 /dev/null tunnel-token
dc() { sudo docker compose -p supportpilot-cloud --env-file review.env -f compose.yml "$@"; }
dc config --quiet
dc --profile edge config --quiet
dc up -d --no-build --wait --wait-timeout 180 db app proxy
dc exec -T proxy nginx -t
dc ps
```

Run this only in a fresh cloud project or verify that the existing project/volume belongs to this deployment before restarting. Prior volume migrations must use a compatible logical restore. The DNS alias `postgres.railway.internal` exists only on the internal Compose network and satisfies the candidate's private-host validation without an app change. DB TCP uses SCRAM. The app applies packaged SQL under an advisory lock, verifies immutable checksums and seeds the offline catalog automatically. Keep `review.env` mode 0600, no keys in the build or shell history, and no Compose output that dumps effective secrets. Keep Docker logging bounded on the dedicated host. If startup fails, check safe application error category, DB readiness and schema or filesystem permissions. Never remove a retained volume to clear an error.

```sh
for service in db app proxy; do
  sudo docker inspect "$(dc ps -q "$service")" \
    --format '{{.Name}} {{.Image}} {{json .HostConfig.PortBindings}} {{json .NetworkSettings.Networks}}'
done
sudo docker inspect "$(dc ps -q app)" \
  --format '{{.Config.User}} privileged={{.HostConfig.Privileged}} cap_add={{json .HostConfig.CapAdd}} devices={{json .HostConfig.Devices}} mounts={{json .Mounts}}'
dc exec -T app sh -c 'id -u; awk "/^(CapEff|CapPrm|NoNewPrivs):/{print}" /proc/1/status; test ! -u /usr/bin/mount && test ! -g /usr/bin/mount && test ! -u /usr/bin/umount && test ! -g /usr/bin/umount'
dc exec -T app python -c 'import os; assert "OPENAI_API_KEY" not in os.environ; assert all(os.environ[k] == "0" for k in ("SUPPORTPILOT_ALLOW_PAID", "SUPPORTPILOT_LIVE_CHAT", "SUPPORTPILOT_LIVE_VOICE", "SUPPORTPILOT_RESERVATION_LIMIT_MILLS"))'
dc exec -T app python -c 'import os, urllib.request as u; host = {"Host": os.environ["SUPPORTPILOT_ORIGIN"].removeprefix("https://")}; [print(u.urlopen(u.Request("http://127.0.0.1:8080"+path, headers=host), timeout=3).read().decode()) for path in ("/api/health","/api/ready")]'
dbsql() { dc exec -T db psql -X -qAt -v ON_ERROR_STOP=1 -U supportpilot_review -d supportpilot "$@"; }
dbsql -c "SELECT extversion FROM pg_extension WHERE extname='vector';"
dbsql -c 'SELECT reservations,chat_reservations,policy_seed_reservations FROM m1_voice_budget WHERE singleton;'
sudo docker stats --no-stream $(dc ps -q)
```

Validate running image IDs against approved IDs. Require no published ports, DB on the internal network only, app UID 10001, zero capabilities, `NoNewPrivs: 1`, no mounts/devices, expected health bodies `ok` and `ready`, vector 0.8.7 and ledger `0|0|0`. Record boot/loaded CPU, RAM and disk. Run the [isolated NGINX ingress fixture](https://github.com/KTBarnette/SupportPilot/blob/4f372b62548ed07c0942352e5068300527f3c639/docs/release-review/FINAL_HOSTED_ACCEPTANCE_PLAN.md#local-ingress-fixture) in a disposable project on a separate nonoverlapping subnet, adjusting the proxy and synthetic config consistently. Expect trusted forwarding, spoof rejection, unbuffered first SSE frame, WS 101, both independent 429 limits and recovered slots. Hold ingress if any check fails. Fixture starts no app or connector.

## 5. Enable operator-only HTTPS, then run hosted gates

1. With separate DNS/edge authorization, create a **Cloudflare One → Access controls → Applications → Add an application → Self-hosted** application for the exact hostname. Allow only the approved operator email via email OTP, with a short session, deny by default and no bypass policy. Under **Networks → Connectors → Cloudflare Tunnels**, create a remotely managed named tunnel. Its public hostname route points to `http://proxy:8080`. Set **HTTP Host Header** to the approved hostname. Under **Additional application settings → Access**, enable **Protect with Access** and set the actual team name and exact application audience. Verify the route requires Access JWT validation before activating the connector. Ensure exact DNS points to that tunnel only, the proxy resolves, the zone serves trusted TLS and API responses bypass cache. [Origin parameters](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/configure-tunnels/origin-parameters/) · [Access application](https://developers.cloudflare.com/cloudflare-one/access-controls/applications/http-apps/self-hosted-public-app/) · [Cache rules](https://developers.cloudflare.com/cache/how-to/cache-rules/)
2. With shell tracing off, enter the tunnel token into the existing private file without putting it on the command line. Docker file-backed secrets retain host permission behavior. Verify the effective container user and make the token readable to only that user, using numeric ownership on this dedicated VM if needed. Use a password manager or protected editor. Find the image user with `sudo docker image inspect --format '{{.Config.User}}' IMAGE`, using the pinned tunnel reference from Compose. For a numeric non-root image UID, set the token owner to that UID with `sudo chown "$tunnel_uid" tunnel-token` and keep mode 0600. With the token file still empty, verify read permission without disclosing its contents, or diagnose a permission error privately when the connector starts. Start with `dc --profile edge up -d --no-build tunnel` and check `dc --profile edge ps` and the dashboard's **Healthy** status. From an external connection run `curl -sSI "https://$review_host/"` without a session. Require a trusted TLS connection and Access login redirect or denial. Verify the public VM IP has no app listener and the OCI rules expose only approved SSH. If unhealthy, check DNS, hostname, Access audience and port 7844. Stop tunnel immediately if an unapproved browser reaches the app or another origin path exists.
3. Run [Gates A and B](HOSTED_ACCEPTANCE.md) with an external operator Chrome profile. Compare ledger before and after. External health proceeds through Access using the browser. Capture clean context isolation and restart before live activation. An offline smoke uses `starter-flex` for the receipt so `pro-fee` stays available. On failure, keep reviewer deny in place, retain the DB and diagnose the specific failing layer.
4. With separate live authorization only, follow [Gate C](HOSTED_ACCEPTANCE.md). Keep Access operator-only. After acceptance disable live flags and remove the key unless a separate reviewer allowance is approved. Under no circumstances increase a cap to recover an unauthorized or failed test. Keep the cumulative ledger and the receipt volume.
5. With explicit release and reviewer approval, add only the approved reviewers to the exact email policy and deliver access directions separately. Run [Gate D](HOSTED_ACCEPTANCE.md) as a clean authorized external user, including microphone permission and the allowed paid or documented offline capabilities. Verify all three submission links. If the independent hosted live interaction expectation is unmet, leave final submission at NO-GO.

## 6. Monitor, back up, recover and tear down

- Record the authorized window and owner. Use `dc ps`, `sudo docker stats --no-stream $(dc ps -q)`, `df -h /`, the safe ledger query, Cloudflare connector status and cloud cost/usage dashboards. Track 429/503, CPU/RAM, disk, external browser startup, OCI reclamation notifications and unexpected SKUs. A cost alert is visibility. Review free usage and approved scope before resuming after a limit event.
- Before live activity or a release change, make a protected logical backup with `umask 077; dc exec -T db pg_dump -Fc -U supportpilot_review -d supportpilot > supportpilot-backup.dump`. Require `test -s supportpilot-backup.dump` and `dc exec -T db pg_restore -l < supportpilot-backup.dump >/dev/null`. Record `sha256sum supportpilot-backup.dump`, encrypt and transfer to approved off-instance storage. Verify a restore in an isolated disposable DB before relying on it. Preserve policy, sessions, receipts and the budget ledger. No destructive downgrade or restoring older reservations to reopen a budget.
- For a restart drill, `dc restart app` then `dc up -d --no-build --wait app`. Repeat with `dc restart db` and `dc up -d --no-build --wait db app`. Observe readiness, same session/receipt and ledger. Check `dc --profile edge ps` and a fresh browser. Roll back only to approved recorded image IDs with compatible migration history. An incompatible checksum or first-release failure requires taking the route down and retaining the volume for a reviewed fix. Recover from a lost VM through the backup on an independently approved cloud instance.
- To revoke all access while retaining data, `dc --profile edge stop tunnel`. Revoke Access sessions/roster and rotate the app code or provider key as separately approved. A new app code by itself does not revoke sessions already issued. To hold the stack, `dc stop proxy app db`. After review ends, authorize and remove the Cloudflare route, DNS and token, revoke credentials, and remove the VM and unused volumes/IP/backups only after the encrypted archive and retention decision are confirmed. Verify final account inventory and costs. Never use `down -v` on a retained release project.

## Independent AWS fallback

After the OCI capacity timebox, use **AWS Billing and Cost Management → Free Tier / Credits** in an approved personal account. Verify plan, remaining usable credit, expiration after the planned review window, availability and covered charges for instance, storage, IPv4, outbound transfer and any authorized snapshot. Log the quote and authorization. In **EC2 → Launch instances**, choose an eligible Ubuntu 24.04 ARM64 AMI, non-Spot `t4g.small` at the minimum or an eligible 4 GiB shape if confirmed, Standard CPU credit mode if offered, an encrypted 30–50 GiB gp3 root volume retained on termination, a dedicated security group with restricted SSH only, and an ephemeral address covered by the plan. No ALB, NAT gateway or open DB port. Review before launching. Require healthy status checks, then run steps 2–6 unchanged on that cloud VM. If capacity, memory, DNS/Access or cost fails, preserve evidence and stop before exposure. Use the paid contingency only after explicit authorization. [EC2 Free Tier console criteria](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ec2-free-tier-usage.html)

### Verify AWS fallback eligibility without provisioning

Verified against AWS documentation on November 28, 2026 Central. Account-specific results are pending. Use these read-only checks if the OCI path fails. AWS launch, account creation and account changes require separate authorization.

1. Sign in to the approved **personal** AWS account and verify the active account/role matches that account. In **Billing and Cost Management → Home / Free Tier**, record the plan status, available credits, days remaining and expiration. For newer accounts require an active Free Plan under this fallback. The July 15, 2025 plan split matters. For a legacy or paid plan, treat the fallback as blocked pending a separate review of applicable credits and billing risk. [AWS plans](https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/free-tier-plans.html) · [Usage and expiration](https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/tracking-free-tier-usage.html)
2. In **Billing and Cost Management → Credits**, open each active award and verify its remaining balance, expiration and applicable products. Check **Bills → Savings** for the current estimated balance and **Bills → Charges by service** for existing usage that could consume credits. Record the earlier end of plan or award and the smaller usable balance after competing usage. Keep account IDs and claim codes private. [AWS credit rules](https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/useconsolidatedbilling-credits.html)
3. In the candidate Region, open **EC2 → Launch instances** for inspection only. Verify the eligible non-Spot ARM64 instance, supported Ubuntu 24.04 AMI with no Marketplace license charge, and encrypted 30–50 GiB gp3. Confirm needed type offerings without treating them as a capacity guarantee. Prefer Standard CPU credits where available. Check EC2 permissions under the authorized personal principal. Stop before launch. [EC2 eligibility](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ec2-free-tier-usage.html)
4. In the [AWS Pricing Calculator](https://calculator.aws/), model the actual region, hours, instance, gp3, ephemeral public IPv4, egress and any planned backup storage through review and teardown. Confirm each line is covered and leave headroom for runtime and existing account use. Record both gross and expected net cost. Stop if coverage, AMI eligibility, billing permissions or available balance are uncertain. [Public IPv4 pricing](https://aws.amazon.com/vpc/pricing/)
5. Record date, region, plan status, expiry, credit eligibility, estimated cost envelope and teardown buffer. If all checks pass, seek separate launch authorization before using the preceding fallback procedure. No AWS eligibility, credit or capacity inferred from general published offers.

Optional read-only CLI cross-check, with the personal profile and supported endpoint/target Regions supplied by the operator:

```sh
aws freetier get-account-plan-state --profile "$aws_personal_profile" --region "$aws_billing_region" \
  --query '{plan:accountPlanType,status:accountPlanStatus,remaining:accountPlanRemainingCredits.amount,expires:accountPlanExpirationDate}'
aws ec2 describe-instance-types --profile "$aws_personal_profile" --region "$aws_target_region" \
  --filters Name=free-tier-eligible,Values=true Name=processor-info.supported-architecture,Values=arm64 \
  --query 'InstanceTypes[].{type:InstanceType,memoryMiB:MemoryInfo.SizeInMiB}'
aws ec2 describe-instance-type-offerings --profile "$aws_personal_profile" --region "$aws_target_region" \
  --location-type availability-zone --filters "Name=instance-type,Values=$aws_candidate_type" \
  --query 'InstanceTypeOfferings[].Location'
```

[Plan-state command](https://docs.aws.amazon.com/cli/latest/reference/freetier/get-account-plan-state.html) · [Regional offerings command](https://docs.aws.amazon.com/cli/latest/reference/ec2/describe-instance-type-offerings.html)
