#!/bin/sh
set -eu
mkdir -p /run/oraya-secrets
chmod 0755 /run/oraya-secrets
for name in room_token db_app_password gemini_api_key; do
    install -m 0400 -o 10001 -g 10001 "/run/secrets/$name" "/run/oraya-secrets/$name"
done
exec gosu 10001:10001 "$@"
