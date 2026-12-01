#!/usr/bin/env bash
# Restore test (PLAN 11.7): decrypt the newest encrypted backup from the backups repository
# clone, restore it into a scratch database and compare row counts with the live database.
# Prints the elapsed seconds: the measured RTO for docs/capacity.md.
set -euo pipefail
db="${BACKUP_DB:-faultlines}"
scratch="${db}_restore_scratch"
key="${AGE_KEY:-$HOME/.config/faultlines/age.key}"
winuser=$(cmd.exe /c "echo %USERNAME%" 2>/dev/null | tr -d '\r')
repo="${BACKUP_REPO:-/mnt/c/Users/$winuser/faultlines-backups}"

newest=$(ls -1 "$repo" | grep -E "^$db-.*\.age(\.part[0-9]+)?$" | sed -E 's/\.part[0-9]+$//' | sort -u | tail -1)
[ -n "$newest" ] || { echo "no encrypted backup in $repo" >&2; exit 1; }
work=$(mktemp -d)
trap 'rm -rf "$work"; dropdb --if-exists "$scratch"' EXIT

start=$(date +%s)
if ls "$repo/$newest".part* >/dev/null 2>&1; then cat "$repo/$newest".part* >"$work/in.age"; else cp "$repo/$newest" "$work/in.age"; fi
age -d -i "$key" -o "$work/db.dump" "$work/in.age"
dropdb --if-exists "$scratch"
createdb "$scratch"
pg_restore --no-owner --dbname="$scratch" "$work/db.dump"
seconds=$(($(date +%s) - start))

counts() { # table row counts, one line per table
  psql -d "$1" -tAc "select table_name from information_schema.tables where table_schema = 'public' and table_type = 'BASE TABLE' order by 1" |
    while read -r t; do echo "$t $(psql -d "$1" -tAc "select count(*) from \"$t\"")"; done
}
live=$(counts "$db")
restored=$(counts "$scratch")
if [ "$live" = "$restored" ]; then
  echo "restore OK from $newest: $(echo "$live" | wc -l) tables, row counts equal, ${seconds}s"
else
  echo "MISMATCH between live and restored row counts:" >&2
  diff <(echo "$live") <(echo "$restored") >&2 || true
  exit 1
fi
