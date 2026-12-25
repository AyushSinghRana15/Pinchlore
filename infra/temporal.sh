#!/bin/sh
# Prepares Temporal's own databases ("schema") and its namespace ("namespace"). Safe to run again.
set -eu
if [ "$1" = schema ]; then
  SQL_PASSWORD=$(cat /run/secrets/db_temporal_password); export SQL_PASSWORD
  for pair in temporal:temporal temporal_visibility:visibility; do
    tool="temporal-sql-tool --plugin postgres12 --ep db -p 5432 -u temporal --db ${pair%%:*}"
    dir=/etc/temporal/schema/postgresql/v12/${pair##*:}/versioned
    $tool update-schema -d "$dir" >/dev/null 2>&1 || { $tool setup-schema -v 0.0; $tool update-schema -d "$dir"; }
  done
else
  export TEMPORAL_ADDRESS=temporal:7233
  for _ in $(seq 60); do
    temporal operator namespace describe -n default >/dev/null 2>&1 && exit 0
    # Finished workflows are forgotten after 3 days. They only ever held IDs.
    temporal operator namespace create -n default --retention 72h >/dev/null 2>&1 || sleep 2
  done
  exit 1
fi
