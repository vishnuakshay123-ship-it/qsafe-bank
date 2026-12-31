#!/bin/sh
# Makes the private key that signs every transfer (crypto layer 7).
#
# Run it from the repository root, in the throwaway "tools" container:
#     docker compose run --rm tools sh /pki/make-transfer-key.sh
#
# Run it only once. With a new key, the signatures on older transfers no longer check out.
#
# Phase 1 uses a classical elliptic-curve key on purpose: Shor's algorithm breaks it.

set -eu
umask 077                                   # only the file's owner can read it
cd /secrets                                 # the folder secrets/ on the laptop
mkdir -p transfer

if [ -f transfer/transfer.key ]; then
    echo "secrets/transfer/transfer.key already exists, so nothing was changed."
    exit 0
fi

openssl genpkey -quiet -algorithm EC -pkeyopt ec_paramgen_curve:P-256 -out transfer/transfer.key

# On a Linux server, hand the file to the app's user (see bank/Dockerfile). Windows doesn't need this.
chown 10001 transfer/transfer.key 2> /dev/null || true

echo "Made secrets/transfer/transfer.key, an ECDSA P-256 key for signing transfers."
