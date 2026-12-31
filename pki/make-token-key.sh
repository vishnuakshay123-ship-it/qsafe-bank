#!/bin/sh
# Makes the private key that signs customers' login tokens (crypto layer 4).
#
# Run it from the repository root, in the throwaway "tools" container:
#     docker compose run --rm tools sh /pki/make-token-key.sh
#
# Running it again replaces the key. After "docker compose restart app", tokens signed
# with the old key stop working, so every customer has to sign in again.
#
# Phase 1 uses a classical RSA key on purpose: Shor's algorithm breaks it.

set -eu
umask 077                                   # only the file's owner can read it
cd /secrets                                 # the folder secrets/ on the laptop
mkdir -p token

openssl genpkey -quiet -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out token/token.key

# On a Linux server, hand the file to the app's user (see bank/Dockerfile). Windows doesn't need this.
chown 10001 token/token.key 2> /dev/null || true

echo "Made secrets/token/token.key, an RSA-2048 key for signing login tokens."
