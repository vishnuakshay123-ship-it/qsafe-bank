#!/bin/sh
# Checks the bank's HTTPS front door from the outside, the way an auditor's scanner does.
#
# Run it from the repository root, while the bank is running:
#     docker compose run --rm tools sh /pki/check-tls.sh
#
# It reports what a modern browser gets on crypto layers 1, 2 and 3, and what a large
# quantum computer could do to each. Then it tries connections the bank may refuse.
# Phase 4 runs the same check again, to show what the post-quantum upgrade changed.

set -u
server=${1:-nginx:443}      # where to connect: the Nginx container, unless told otherwise
ca=${2:-/ca/ca.crt}         # the CA certificate to check against
name=qsafe.localhost        # the website we ask for

# Connect once and print what was agreed. Extra options go to OpenSSL.
connect() {
    openssl s_client -connect "$server" -servername "$name" -verify_hostname "$name" \
        -CAfile "$ca" "$@" < /dev/null 2>&1
}

# Pick one value out of a report:  field "Ciphersuite" "$report"
field() {
    printf '%s\n' "$2" | sed -n "s/^ *$1: *//p" | head -n 1
}

# What a large quantum computer could do to each algorithm.
verdict() {
    case "$1" in
        *MLKEM* | ML-DSA* | mldsa* | SLH-DSA* | slhdsa*)     echo "safe (post-quantum)" ;;
        X25519* | X448* | ECDH* | DH*)                       echo "BROKEN by Shor" ;;
        rsa* | id-ecPublicKey | ecdsa* | ED25519 | ed25519)  echo "BROKEN by Shor" ;;
        *AES_256* | *CHACHA20*)                              echo "safe (Grover only weakens it)" ;;
        *AES_128*)                                           echo "weakened by Grover" ;;
        *)                                                   echo "unknown, check by hand" ;;
    esac
}

row() { printf '  %-23s %-42s %s\n' "$1" "$2" "$3" | sed 's/ *$//'; }

# 1. Connect like a current browser, which offers a post-quantum key exchange first.
report=$(connect -brief -groups X25519MLKEM768:X25519:prime256v1)
if ! printf '%s\n' "$report" | grep -q "CONNECTION ESTABLISHED"; then
    echo "No HTTPS connection to $server. Is the bank running? Check with: docker compose ps" >&2
    printf '%s\n' "$report" >&2
    exit 1
fi
certificate=$(connect | openssl x509 -noout -text)

group=$(field "Negotiated TLS1.3 group" "$report")            # OpenSSL shows post-quantum groups here
[ -n "$group" ] || group=$(field "Peer Temp Key" "$report")   # and classical ones here
key=$(field "Public Key Algorithm" "$certificate")
signature=$(field "Signature type" "$report")
cipher=$(field "Ciphersuite" "$report")
trusted=$(field "Verification" "$report")
[ -n "$trusted" ] || trusted="FAILED: $(field "Verification error" "$report")"

echo "TLS check of https://$name"
echo
row "WHAT A BROWSER GETS" "" "AGAINST A QUANTUM COMPUTER"
row "1. Key exchange" "$group" "$(verdict "$group")"
row "2. Certificate key" "$key $(field "Public-Key" "$certificate")" "$(verdict "$key")"
row "   Handshake signature" "$signature" "$(verdict "$signature")"
row "3. Encryption" "$cipher" "$(verdict "$cipher")"
echo
row "TLS version" "$(field "Protocol version" "$report")" ""
row "Certificate check" "$trusted" ""
row "Certificate expires" "$(field "Not After " "$certificate")" ""

# 2. Try connections that offer the bank only one choice, and see if it accepts.
ask() {
    question=$1
    shift
    if connect -brief "$@" | grep -q "CONNECTION ESTABLISHED"; then answer=yes; else answer=no; fi
    printf '  %-50s %s\n' "$question" "$answer"
}

echo
echo "  DOES THE BANK ACCEPT..."
ask "the older TLS 1.2?" -tls1_2
ask "encryption with 128-bit keys?" -ciphersuites TLS_AES_128_GCM_SHA256
ask "a client that insists on post-quantum ML-KEM?" -groups X25519MLKEM768
