#!/bin/sh
# Encrypted backups of the database and videos.   sh infra/backup.sh now | list | restore [snapshot] | nightly
set -eu
export RESTIC_REPOSITORY="${RESTIC_REPOSITORY:-/backups}" RESTIC_PASSWORD_FILE=/run/secrets/backup_password RESTIC_CACHE_DIR=/tmp/restic
export PGHOST=db PGUSER=postgres PGPASSWORD="$(cat /run/secrets/db_owner_password)"

now() {
  restic cat config >/dev/null 2>&1 || restic init
  # The database goes first: a video it mentions is then always in the copy taken after it.
  pg_dump -Fc --no-owner --exclude-table-data=alembic_version pinchlore > /tmp/pinchlore.dump
  restic backup --quiet --host pinchlore --exclude '*.part' /tmp/pinchlore.dump /media
  rm /tmp/pinchlore.dump
  restic forget --quiet --host pinchlore --keep-daily 7 --keep-weekly 4 --keep-monthly 3 --prune
  restic check --quiet
  echo "Backup finished"
}

restore() {
  # Refuses to touch a database that already holds a family.
  [ "$(psql -d pinchlore -Atc 'SELECT count(*) FROM families')" = 0 ] || { echo "This database already has families in it. Restore into a fresh install."; exit 1; }
  restic restore "${1:-latest}" --host pinchlore --target /tmp/restored
  # Rows only: the fresh install already has the tables, logins and permissions.
  pg_restore -d pinchlore --data-only --disable-triggers --single-transaction /tmp/restored/tmp/pinchlore.dump
  cp -Rp /tmp/restored/media/. /media/
  # Temporal starts empty here, so the agent is told to look again at everything unfinished.
  psql -d pinchlore -q <<'SQL'
INSERT INTO outbox (family_id, member_id, kind) SELECT DISTINCT family_id, teacher_id, 'request' FROM requests WHERE closed_at IS NULL;
INSERT INTO outbox (family_id, member_id, kind)
  SELECT DISTINCT family_id, member_id, 'message' FROM messages WHERE sender = 'member' AND handled_at IS NULL;
INSERT INTO outbox (family_id, member_id, kind, ref)
  SELECT family_id, member_id, 'attempt', id FROM recordings WHERE kind = 'attempt' AND state IN ('uploaded', 'ready') AND differences IS NULL;
SQL
  rm -r /tmp/restored
  echo "Restore finished"
}

case "${1:-}" in
  now) now ;;
  list) restic snapshots ;;
  restore) restore "${2:-}" ;;
  nightly) while :; do now || echo "BACKUP FAILED"; sleep 86400; done ;;
  *) echo "Use: now, list, restore [snapshot] or nightly"; exit 2 ;;
esac
