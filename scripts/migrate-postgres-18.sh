#!/usr/bin/env bash
# One-time migration of the Postgres 16 volume (postgres_data) to Postgres 18
# (postgres18_data). Dump with a pg16 container, restore into the new pg18
# service. The old volume is left untouched as a backup.
#
# Usage (from repo root, after `git pull`):
#   scripts/migrate-postgres-18.sh                         # prod compose
#   scripts/migrate-postgres-18.sh infra/docker-compose.yml  # local dev compose
set -euo pipefail

COMPOSE_FILE="${1:-infra/docker-compose.prod.yml}"
ENV_FILE="${ENV_FILE:-.env}"

dc() {
  if [[ -f "$ENV_FILE" ]]; then
    docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" "$@"
  else
    docker compose -f "$COMPOSE_FILE" "$@"
  fi
}

# Same values compose uses for POSTGRES_USER / POSTGRES_DB
if [[ -f "$ENV_FILE" ]]; then
  set -a; source "$ENV_FILE"; set +a
fi
PG_USER="${POSTGRES_USER:-kronos}"
PG_DB="${POSTGRES_DB:-kronos}"

PROJECT="$(dc config | awk '/^name:/ {print $2; exit}')"
OLD_VOL="${PROJECT}_postgres_data"
NEW_VOL="${PROJECT}_postgres18_data"
DUMP="pg16-${PG_DB}-$(date +%Y%m%d-%H%M%S).dump"
TMP="kronos-pg16-migrate"

if ! docker volume inspect "$OLD_VOL" >/dev/null 2>&1; then
  echo "No Postgres 16 volume '$OLD_VOL' found: nothing to migrate."
  exit 0
fi
if docker volume inspect "$NEW_VOL" >/dev/null 2>&1; then
  echo "Target volume '$NEW_VOL' already exists. Remove it first if you want to re-run:"
  echo "  docker compose -f $COMPOSE_FILE down && docker volume rm $NEW_VOL"
  exit 1
fi

wait_ready() {  # $1 = command prefix that runs pg_isready
  for _ in $(seq 1 60); do
    if "$@" pg_isready -U "$PG_USER" -d "$PG_DB" >/dev/null 2>&1; then return 0; fi
    sleep 1
  done
  echo "Postgres did not become ready" >&2
  return 1
}

echo "==> Stopping the stack (old pg16 container + trader)"
dc stop >/dev/null 2>&1 || true
# Drop the old postgres container so the new definition (pg18) is used next.
dc rm -f postgres >/dev/null 2>&1 || true

echo "==> Dumping '$PG_DB' from $OLD_VOL with postgres:16"
docker rm -f "$TMP" >/dev/null 2>&1 || true
docker run -d --name "$TMP" -e POSTGRES_PASSWORD=unused \
  -v "$OLD_VOL":/var/lib/postgresql/data postgres:16-alpine >/dev/null
trap 'docker rm -f "$TMP" >/dev/null 2>&1 || true' EXIT
wait_ready docker exec "$TMP"
docker exec "$TMP" pg_dump -U "$PG_USER" -d "$PG_DB" -Fc > "$DUMP"
docker rm -f "$TMP" >/dev/null
echo "    wrote $DUMP ($(du -h "$DUMP" | cut -f1))"

echo "==> Starting postgres:18 on new volume $NEW_VOL"
dc up -d postgres
wait_ready dc exec -T postgres

echo "==> Restoring into Postgres 18"
dc exec -T postgres pg_restore -U "$PG_USER" -d "$PG_DB" --no-owner --clean --if-exists < "$DUMP"

echo "==> Row counts after restore"
dc exec -T postgres psql -U "$PG_USER" -d "$PG_DB" -qAt -c "ANALYZE;" -c \
  "SELECT relname || ': ' || n_live_tup FROM pg_stat_user_tables ORDER BY relname;" || true

cat <<EOF

Done. Postgres 18 is running with your data. Start the rest of the stack:
  docker compose -f $COMPOSE_FILE --env-file $ENV_FILE up -d --build

Kept as backup: volume '$OLD_VOL' and file '$DUMP'.
Once everything looks good:  docker volume rm $OLD_VOL
EOF
