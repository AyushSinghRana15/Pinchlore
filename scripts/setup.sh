#!/bin/sh
# Makes random database passwords once. Safe to run again.
set -eu
cd "$(dirname "$0")/.."
umask 077
mkdir -p infra/secrets
for name in db_owner_password db_app_password db_relay_password db_temporal_password; do
  [ -s "infra/secrets/$name" ] || openssl rand -hex 24 | tr -d '\n' > "infra/secrets/$name"
done
echo "Database passwords are ready. Start with: docker compose up --build -d --wait"
