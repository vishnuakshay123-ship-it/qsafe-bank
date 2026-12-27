#!/bin/sh
# Makes the key and the certificate that sign PDF bank statements (crypto layer 8).
#
# Run it from the repository root, in the throwaway "tools" container:
#     docker compose run --rm tools sh /pki/make-statement-cert.sh
#
# Running it again replaces both. Older statements still check out, because every
# PDF carries the certificate it was signed with, and the CA vouches for that one too.
#
# Phase 1 uses a classical RSA key on purpose: Shor's algorithm breaks it.
#
#   In the container        On the laptop
#   /pki (read-only)        pki/                 the recipes: statement.cnf and this script
#   /ca                     secrets/ca/          the CA, made by pki/make-certs.sh
#   /statement              secrets/statement/   what the app gets: its key, its certificate and the CA certificate

set -eu
umask 077                    # new files can be read only by their owner
work=$(mktemp -d)            # scratch space inside the container, deleted at the end
trap 'rm -rf "$work"' EXIT

if [ ! -f /ca/ca.key ]; then
    echo "There is no CA yet. Make it first, with pki/make-certs.sh." >&2
    exit 1
fi

# A new key, and a request (CSR) that the CA signs to make the certificate.
openssl genpkey -quiet -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out "$work/statement.key"
openssl req -new -config /pki/statement.cnf -key "$work/statement.key" -out "$work/statement.csr"
openssl x509 -req -in "$work/statement.csr" -CA /ca/ca.crt -CAkey /ca/ca.key -sha256 -days 1000 \
    -extfile /pki/statement.cnf -extensions statement_rules -out "$work/statement.crt"

# Check the result before the app gets it.
openssl verify -CAfile /ca/ca.crt "$work/statement.crt" > /dev/null

# Hand the app its key, its certificate and the CA certificate. Never the CA's key.
cp "$work/statement.key" /statement/statement.key
cp "$work/statement.crt" /statement/statement.crt
cp /ca/ca.crt /statement/ca.crt
chmod 644 /statement/statement.crt /statement/ca.crt     # certificates are public

# On a Linux server, hand the key to the app's user (see bank/Dockerfile). Windows doesn't need this.
chown 10001 /statement/statement.key 2> /dev/null || true

echo
echo "Made an RSA-2048 key and its certificate in secrets/statement/:"
openssl x509 -in /statement/statement.crt -noout -subject -issuer -enddate | sed 's/^/   /'
