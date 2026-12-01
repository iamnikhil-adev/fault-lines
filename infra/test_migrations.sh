#!/usr/bin/env bash
# Migrations go up, down and up again on a scratch database; then check change_seq behaviour.
# Usage: DATABASE_URL=postgres://.../scratch?sslmode=disable bash infra/test_migrations.sh
# The database named in DATABASE_URL is DROPPED. Its name must contain "scratch".
set -euo pipefail
cd "$(dirname "$0")/.."
: "${DATABASE_URL:?set DATABASE_URL to a scratch database}"
name=${DATABASE_URL%%\?*}
case "${name##*/}" in
  *scratch*) ;;
  *) echo "refusing: database name must contain 'scratch'" >&2; exit 1 ;;
esac

mate() { dbmate --no-dump-schema -d infra/migrations/shared -d infra/migrations/vm "$@"; }

mate drop
mate up
for _ in infra/migrations/*/*.sql; do mate rollback; done
left=$(psql "$DATABASE_URL" -tAc "select count(*) from pg_class c
  join pg_namespace n on n.oid = c.relnamespace
  where n.nspname = 'public' and c.relkind in ('r', 'm', 'S') and c.relname <> 'schema_migrations'")
[ "$left" = 0 ] || { echo "rollback left $left relations" >&2; exit 1; }
mate up
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -q -f infra/test_change_seq.sql
echo "migrations OK: up, down, up; change_seq checks passed"
