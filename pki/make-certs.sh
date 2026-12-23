#!/bin/sh
# Makes QSafe Bank's test certificate authority (CA) and the bank's HTTPS certificate.
#
# Run it from the repository root, in the throwaway "tools" container:
#     docker compose run --rm tools sh /pki/make-certs.sh
#
# First run: makes the CA, then a key and a certificate for the HTTPS front door.
# Later runs: keep the CA and issue a fresh server certificate (a renewal).
#
# Phase 1 uses classical RSA keys on purpose: Shor's algorithm breaks them.
#
#   In the container        On the laptop
#   /pki (read-only)        pki/          the recipes: ca.cnf, server.cnf and this script
#   /ca                     secrets/ca/   the CA's key and certificate
#   /tls                    secrets/tls/  what Nginx gets: its key, its certificate and the CA certificate

set -eu
umask 077                    # new files can be read only by their owner
work=$(mktemp -d)            # scratch space inside the container, deleted at the end
trap 'rm -rf "$work"' EXIT

echo "Using $(openssl version)"

# 1. The certificate authority: made once, then kept.
if [ -f /ca/ca.key ]; then
    echo "1. Keeping the existing CA."
else
    echo "1. Making the CA: an RSA-3072 key and a certificate valid for 3 years ..."
    openssl genpkey -quiet -algorithm RSA -pkeyopt rsa_keygen_bits:3072 -out /ca/ca.key
    openssl req -x509 -config /pki/ca.cnf -key /ca/ca.key -sha256 -days 1095 -out /ca/ca.crt
fi

# 2. The server: a new key, and a request (CSR) that the CA signs to make the certificate.
echo "2. Making the server's RSA-2048 key and a certificate valid for 200 days ..."
openssl genpkey -quiet -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out "$work/server.key"
openssl req -new -config /pki/server.cnf -key "$work/server.key" -out "$work/server.csr"
openssl x509 -req -in "$work/server.csr" -CA /ca/ca.crt -CAkey /ca/ca.key -sha256 -days 200 \
    -extfile /pki/server.cnf -extensions server_rules -out "$work/server.crt"

# 3. Check the result before Nginx gets it.
echo "3. Checking ..."
openssl verify -CAfile /ca/ca.crt -verify_hostname qsafe.localhost "$work/server.crt" > /dev/null
echo "   OK: the new certificate is valid for qsafe.localhost."

# The safety net at work: the CA signs a certificate for a real website's name,
# and the check refuses it, because of the CA's name constraints.
printf 'subjectAltName = DNS:www.example.com\n' > "$work/fake.ext"
openssl req -new -config /pki/server.cnf -key "$work/server.key" -subj "/CN=www.example.com" -out "$work/fake.csr"
openssl x509 -req -in "$work/fake.csr" -CA /ca/ca.crt -CAkey /ca/ca.key -days 1 \
    -extfile "$work/fake.ext" -out "$work/fake.crt" 2> /dev/null
if openssl verify -CAfile /ca/ca.crt "$work/fake.crt" > "$work/fake.out" 2>&1; then
    echo "   PROBLEM: a certificate for www.example.com passed the check. Stop here." >&2
    exit 1
elif grep -q "permitted subtree violation" "$work/fake.out"; then
    echo "   OK: a certificate for www.example.com, signed by this CA, is refused (\"permitted subtree violation\")."
else
    cat "$work/fake.out" >&2
    exit 1
fi

# 4. Hand Nginx its key, its certificate and the CA certificate. Never the CA's key.
cp "$work/server.key" /tls/server.key
cp "$work/server.crt" /tls/server.crt
cp /ca/ca.crt /tls/ca.crt

echo
echo "Done. The bank's certificate:"
openssl x509 -in /tls/server.crt -noout -subject -issuer -enddate | sed 's/^/   /'
echo
echo "The CA's thumbprint. Windows shows the same 40 characters when you trust the CA:"
openssl x509 -in /ca/ca.crt -noout -fingerprint -sha1 | sed 's/.*=//; s/://g; s/\(.\{8\}\)/\1 /g; s/ $//; s/^/   /'
