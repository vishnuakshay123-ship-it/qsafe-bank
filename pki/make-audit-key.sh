#!/bin/sh
# Makes the private key that signs the audit log, the bank's logbook (crypto layer 8).
#
# Run it from the repository root, in the throwaway "tools" container:
#     docker compose run --rm tools sh /pki/make-audit-key.sh
#
# Run it only once. With a new key, the signatures on older entries no longer check out.
#
# Phase 1 uses a classical RSA key on purpose: Shor's algorithm breaks it.

set -eu
umask 077                                   # only the file's owner can read it
cd /secrets                                 # the folder secrets/ on the laptop
mkdir -p audit

if [ -f audit/audit.key ]; then
    echo "secrets/audit/audit.key already exists, so nothing was changed."
    exit 0
fi

openssl genpkey -quiet -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out audit/audit.key

# On a Linux server, hand the file to the app's user (see bank/Dockerfile). Windows doesn't need this.
chown 10001 audit/audit.key 2> /dev/null || true

echo "Made secrets/audit/audit.key, an RSA-2048 key for signing the audit log."
