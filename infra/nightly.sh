#!/usr/bin/env bash
# Nightly job (PLAN 12): run `make sync` unless one succeeded in the last 20 hours.
# Windows Task Scheduler runs: wsl.exe -d Ubuntu -- <repo>/infra/nightly.sh   (step 2.7, after approval)
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
state="${XDG_STATE_HOME:-$HOME/.local/state}/faultlines"
mkdir -p "$state" "$root/logs"
stamp="$state/last_sync_ok"
log="$root/logs/nightly-$(date +%F).log"
export PATH="$HOME/.local/bin:/usr/local/bin:$PATH"

if [ -f "$stamp" ] && [ $(($(date +%s) - $(stat -c %Y "$stamp"))) -lt $((20 * 3600)) ]; then
  echo "$(date -Is) skipped: last successful sync is under 20 hours old" >>"$log"
  exit 0
fi
cd "$root"
# .env values hold & and ?, so read them as text instead of sourcing the file;
# tr drops the CR a Windows editor leaves (libpq then rejects channel_binding=require\r)
NEON_READONLY_URL=$(grep -m1 '^NEON_READONLY_URL=' .env | cut -d= -f2- | tr -d '\r')
DATABASE_URL=$(grep -m1 '^DATABASE_URL=' .env | cut -d= -f2- | tr -d '\r')
NEON_COLLECTOR_URL=$(grep -m1 '^NEON_COLLECTOR_URL=' .env | cut -d= -f2- | tr -d '\r')
export NEON_READONLY_URL NEON_COLLECTOR_URL DATABASE_URL
echo "$(date -Is) sync started" >>"$log"
if make sync >>"$log" 2>&1; then
  touch "$stamp"
  echo "$(date -Is) sync ok" >>"$log"
  # a failed backup is logged loudly but does not undo the sync
  make backup >>"$log" 2>&1 && echo "$(date -Is) backup ok" >>"$log" ||
    echo "$(date -Is) backup FAILED" >>"$log"
else
  echo "$(date -Is) sync FAILED" >>"$log"
  exit 1
fi
