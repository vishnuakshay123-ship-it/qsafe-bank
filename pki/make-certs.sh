#!/bin/sh
# Makes QSafe Bank's test certificate authority (CA) and a certificate for each of its three servers.
#
# Run it from the repository root, in the throwaway "tools" container:
#     docker compose run --rm tools sh /pki/make-certs.sh
#
# First run: makes the CA, then a key and a certificate for each server.
# Later runs: keep the CA and issue fresh server certificates (a renewal).
#
# Phase 1 uses classical RSA keys on purpose: Shor's algorithm breaks them.
#
#   In the container        On the laptop
#   /pki (read-only)        pki/              the recipes: ca.cnf, server.cnf and this script
#   /ca                     secrets/ca/       the CA's key and certificate
#   /tls                    secrets/tls/      what Nginx gets: its key, its certificate and the CA certificate
#   /tls-app                secrets/tls-app/  what the app gets: its key and its certificate
#   /tls-db                 secrets/tls-db/   what the database gets: its key and its certificate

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

# 2. The servers: each gets a new key, and a request (CSR) that the CA signs to make its certificate.
make_certificate() {
    export SERVER_NAME="$1"  # server.cnf puts this name into the certificate
    openssl genpkey -quiet -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out "$work/server.key"
    openssl req -new -config /pki/server.cnf -key "$work/server.key" -out "$work/server.csr"
    openssl x509 -req -in "$work/server.csr" -CA /ca/ca.crt -CAkey /ca/ca.key -sha256 -days 200 \
        -extfile /pki/server.cnf -extensions server_rules -out "$work/server.crt" 2> "$work/problems" ||
        { cat "$work/problems" >&2; exit 1; }
    # Check the result before the server gets it.
    openssl verify -CAfile /ca/ca.crt -verify_hostname "$SERVER_NAME" "$work/server.crt" > /dev/null
    cp "$work/server.key" "$work/server.crt" "$2"
    chmod 644 "$2/server.crt"                # certificates are public
    echo "   OK: $SERVER_NAME, until $(openssl x509 -in "$2/server.crt" -noout -enddate | cut -d= -f2)"
}
echo "2. Making an RSA-2048 key and a certificate, valid for 200 days, for each server ..."
make_certificate qsafe.localhost /tls        # the front door shows it to customers' browsers
make_certificate app.localhost   /tls-app    # the app shows it to the front door
make_certificate db.localhost    /tls-db     # the database shows it to the app
cp /ca/ca.crt /tls/ca.crt                    # Nginx also gets the CA's certificate, but never the CA's key

# On a Linux server, hand the app's key to the app's user (see bank/Dockerfile). Windows doesn't need this.
chown 10001 /tls-app/server.key 2> /dev/null || true

# 3. The safety net at work: the CA signs a certificate for a real website's name,
# and the check refuses it, because of the CA's name constraints.
echo "3. Checking the safety net ..."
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

echo
echo "Done. The CA's thumbprint. Windows shows the same 40 characters when you trust the CA:"
openssl x509 -in /ca/ca.crt -noout -fingerprint -sha1 | sed 's/.*=//; s/://g; s/\(.\{8\}\)/\1 /g; s/ $//; s/^/   /'
