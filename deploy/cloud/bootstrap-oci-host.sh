#!/usr/bin/env bash
# Apply to a dedicated OCI Ubuntu ARM64 host after two independent key-based logins work.
set -euo pipefail
umask 077

if [[ $EUID != 0 || $# != 1 || -z ${SUDO_USER:-} || $SUDO_USER == root ]]; then
    echo 'Usage from the verified SSH login: sudo --preserve-env=SSH_CONNECTION bash bootstrap-oci-host.sh AUTHORIZED_IPV4' >&2
    exit 2
fi

. /etc/os-release
if [[ $ID != ubuntu || $VERSION_ID != 24.04 || $(dpkg --print-architecture) != arm64 ]]; then
    echo 'This bootstrap requires Ubuntu 24.04 on ARM64.' >&2
    exit 2
fi

operator_ip=$1
read -r peer_ip _ _ local_port <<< "${SSH_CONNECTION:-}"
python3 - "$operator_ip" "$peer_ip" "$local_port" <<'PY'
import ipaddress
import sys

allowed = ipaddress.IPv4Address(sys.argv[1])
if not allowed.is_global or str(allowed) != sys.argv[2] or sys.argv[3] != "22":
    raise SystemExit("Expected SSH from the approved public IPv4 on TCP 22.")
PY
uplink=$(ip -4 -o route show default | awk 'NR==1 {for (i=1; i<NF; i++) if ($i=="dev") print $(i+1)}')
[[ $uplink =~ ^[a-zA-Z0-9_.-]+$ ]]

apt-get update
DEBIAN_FRONTEND=noninteractive apt-get -y upgrade
DEBIAN_FRONTEND=noninteractive apt-get install -y ca-certificates curl nftables unattended-upgrades

# Do not replace OCI's iptables-persistent platform rules, including storage rules.
install -d -m 0755 /etc/supportpilot /etc/systemd/journald.conf.d
staged_rules=$(mktemp /etc/supportpilot/firewall.XXXXXX)
cat > "$staged_rules" <<RULES
add table inet supportpilot_guard
delete table inet supportpilot_guard
table inet supportpilot_guard {
    chain input {
        type filter hook input priority -30; policy drop;
        ct state established,related accept
        iifname "lo" accept
        iifname "$uplink" ip saddr $operator_ip tcp dport 22 accept
        iifname "$uplink" udp sport 67 udp dport 68 accept
    }
    chain forward {
        type filter hook forward priority -30; policy accept;
        iifname "$uplink" ct state != { established, related } counter drop
    }
}
RULES
nft --check --file "$staged_rules"
install -m 0600 "$staged_rules" /etc/supportpilot/firewall.nft
unlink "$staged_rules"

cat > /etc/systemd/system/supportpilot-firewall.service <<'UNIT'
[Unit]
Description=SupportPilot dedicated inbound firewall
DefaultDependencies=no
After=sysinit.target netfilter-persistent.service nftables.service
Before=network.target ssh.service ssh.socket docker.service
Conflicts=shutdown.target

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/sbin/nft --file /etc/supportpilot/firewall.nft
ExecReload=/usr/sbin/nft --file /etc/supportpilot/firewall.nft

[Install]
WantedBy=multi-user.target
UNIT

# OpenSSH takes the first value. Validate the effective result before reloading.
ssh_dropin=/etc/ssh/sshd_config.d/00-supportpilot.conf
saved_ssh=$(mktemp)
had_dropin=0
if [[ -e $ssh_dropin ]]; then
    cp -p "$ssh_dropin" "$saved_ssh"
    had_dropin=1
fi
rollback_ssh() {
    if (( had_dropin )); then
        cp -p "$saved_ssh" "$ssh_dropin"
    else
        unlink "$ssh_dropin"
    fi
    unlink "$saved_ssh"
}
install -m 0644 /dev/null "$ssh_dropin"
cat > "$ssh_dropin" <<'SSH'
PubkeyAuthentication yes
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitRootLogin no
SSH

if ! effective=$(/usr/sbin/sshd -t && /usr/sbin/sshd -T -C "user=$SUDO_USER,host=localhost,addr=$operator_ip"); then
    rollback_ssh
    exit 1
fi
for setting in 'pubkeyauthentication yes' 'passwordauthentication no' 'kbdinteractiveauthentication no' 'permitrootlogin no'; do
    if ! grep -qx "$setting" <<< "$effective"; then
        rollback_ssh
        echo 'The effective SSH settings did not match the hardened profile.' >&2
        exit 1
    fi
done
if ! systemctl reload ssh.service; then
    rollback_ssh
    /usr/sbin/sshd -t && systemctl reload ssh.service
    exit 1
fi
unlink "$saved_ssh"

cat > /etc/apt/apt.conf.d/20auto-upgrades <<'APT'
APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Unattended-Upgrade "1";
APT
cat > /etc/systemd/journald.conf.d/60-supportpilot.conf <<'JOURNAL'
[Journal]
SystemMaxUse=200M
MaxRetentionSec=7day
JOURNAL
systemctl daemon-reload
systemctl enable --now apt-daily.timer apt-daily-upgrade.timer supportpilot-firewall.service
systemctl reload supportpilot-firewall.service
if ! systemctl is-active --quiet chrony.service; then
    timedatectl set-ntp true
fi
systemctl restart systemd-journald.service
nft list table inet supportpilot_guard
timedatectl show -p NTP -p NTPSynchronized
printf '%s\n' 'Keep the current SSH session open until a fresh key-only connection succeeds.'
