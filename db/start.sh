#!/bin/bash
# Starts the database with a lock on its line (crypto layer 9). compose.yaml runs this.

set -euo pipefail                           # stop at the first problem

# PostgreSQL refuses a private key that others can read, and Docker Desktop shows every file from
# the laptop as readable by everyone. So PostgreSQL gets a copy of its own, in memory (/tls).
install --owner=postgres --mode=400 /run/secrets/db_tls_key /tls/server.key

# From here on, the image's own start script takes over, with our settings. In order: who may come
# in, the lock and its two files, TLS 1.3 only, the key exchange, and AES-256-GCM only.
exec docker-entrypoint.sh postgres \
    -c hba_file=/db/pg_hba.conf \
    -c ssl=on \
    -c ssl_cert_file=/db_tls_cert \
    -c ssl_key_file=/tls/server.key \
    -c ssl_min_protocol_version=TLSv1.3 \
    -c ssl_groups="$TLS_GROUPS" \
    -c ssl_tls13_ciphers=TLS_AES_256_GCM_SHA384
