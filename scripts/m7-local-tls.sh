#!/bin/sh
# Disposable certificate for the loopback rehearsal. Never use this key remotely.
set -eu
cd "$(dirname "$0")/.."
target=artifacts/m7-tls
mkdir -p "$target"
openssl req -x509 -newkey rsa:2048 -sha256 -days 1 -nodes -subj '/CN=localhost'   -keyout "$target/key.pem" -out "$target/cert.pem" 2>/dev/null
# The disposable container runs under an unmapped UID. These files never enter the image.
chmod 644 "$target/key.pem" "$target/cert.pem"
