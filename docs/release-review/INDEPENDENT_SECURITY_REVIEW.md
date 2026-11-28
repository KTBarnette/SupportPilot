# Independent final-image review packet

**Historical implementation-side packet.** The later [independent disposition](FINAL_SECURITY_DISPOSITION.md) records the conditional decision and mandatory deployment checks. This is the implementation-side evidence for `b1afba8ba12f463d01f1db1c0d87fcfba78377b3`. Review the images and Railway target before allowing reviewer traffic. Treat local OCI image IDs and future Railway image digests as distinct identifiers.

## Image evidence

| Image | Architecture | Local image ID, SHA-256 | Runtime scan |
|---|---|---|---|
| App | AMD64 | `ee3f91b1655f67b965d644f85ea969866955c06b61ce17fa167a7dc90a171567` | 38 high, 1 critical label |
| App | ARM64 | `bce535eea13902f99c4775213cc5c2f0937f40e97e697b53ec410987e66a8b97` | 38 high, 1 critical label |
| PostgreSQL | AMD64 | `682f3ca35150bf37cbaae9901f93181aa678cefeb3d7abd8aa17e5eeb2773804` | Zero reported vulnerabilities |
| PostgreSQL | ARM64 | `8b807da842ed2caecfe3c00ace1149e035efbf0e5a49570cb6c34ace74b24825` | Zero reported vulnerabilities |

Trivy 0.76.2 scanned all four exported runtime filesystems with a vulnerability database updated at 2026-11-28 01:04:49 UTC, November 27 Chicago time. Both app architectures contain the same 38 high CVE/package rows across 11 CVEs, with zero fixes listed by the scanner. The earlier zstd row, CVE-2026-124851, is absent in this scan. Retain the earlier vendor disposition until the reviewer explains the change. CVE-2026-6653 is absent from all four reports. CVE-2023-45853 is retained as the scanner's critical label. Debian's Bookworm note says the affected MiniZip component was not built from this zlib source package. Review presence of separately installed or bundled copies before accepting that disposition. [Debian MiniZip tracker](https://security-tracker.debian.org/tracker/CVE-2023-45853) · [Debian libxml2 tracker](https://security-tracker.debian.org/tracker/CVE-2026-6653) · [Earlier component review](../../SECURITY_AUDIT.md#final-delivery-image-review)

The four runtime scan reports and their original SHA-256 manifest are in the secure transfer under `evidence/final-release-b1afba8/scans/`. Run `shasum -a 256 -c SHA256SUMS` in that directory to verify them. The scan used `docker buildx build --platform linux/<architecture> --load -f <Dockerfile>`, `docker create`, `docker export`, and `trivy rootfs --skip-db-update --scanners vuln --format json`. The SDK typecheck and local HTTPS smoke used synthetic configuration.

| Residual high finding group | Rows per architecture | Reviewer focus |
|---|---:|---|
| ncurses CVE-2025-69720 | 4 | Service has no TTY or terminal definition input. |
| systemd CVE-2026-16742 | 2 | Libraries are present. The application has no systemd-homed service or home-record handling. |
| libsndfile CVE-2026-37555 | 1 | eSpeak emits PCM WAV from text. Check the application never feeds user-controlled compressed file formats into the decoder. |
| gzip CVE-2026-41992 | 1 | Application exposes no LZH/decompression workflow. |
| util-linux CVE-2026-53613, CVE-2026-53615, CVE-2026-78410 | 24 | Verify UID 10001, cleared setuid/setgid bits on mount tools, and platform capabilities. App topology supplies no app mount or partition workflow. |
| ACL CVE-2026-54369 | 1 | App exposes no ACL changes or user-supplied filesystem paths. |
| zlib CVE-2026-85091 | 1 | App exposes no user-supplied gzip file workflow. |
| libX11 CVE-2026-88806 | 3 | Verify absent display socket and restricted speech subprocess environment. |
| Perl CVE-2026-9538 | 1 | No Perl archive processing or tar upload in request handling. |

Network-disabled container probes confirmed UID 10001 and cleared mount bits on both app architectures. No MiniZip or libxml2 filenames were found in the inspected app library and virtual-environment directories. Both database architectures reported libxml2 2.13.9-r5 and su-exec 0.3-r0, with the gosu executable path resolving to su-exec.

## Independent reviewer decisions

1. Verify the image IDs, the pinned Dockerfiles and the vulnerability report hashes. Recheck current vendor fixes and deployed build provenance. Package mirrors can change between builds, so compare the Railway digests and rescan if they differ or proving identity is impossible.
2. Check the controls on the target: same-origin reviewer admission, Secure HttpOnly cookie, private database with no TCP proxy, one non-root app replica, no added capabilities, no unauthenticated diagnostic access, and default zero paid spend. Keep secret values outside source and captures.
3. Review the planner contract: strict allowlist, model choices restricted to independent reads, workspace and evidence fencing, explicit scoped confirmation, transaction idempotency, and paid admission through the ledger.
4. Record reviewer, date, exact digests, per-finding disposition and any required remediation. Make an explicit recommendation to proceed or hold. Sustained reviewer use and provider activation require approval for their budget and access window.

The independent decision is recorded separately. Deployed Railway digests are pending.
