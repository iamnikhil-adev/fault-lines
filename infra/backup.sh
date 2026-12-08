#!/usr/bin/env bash
# Nightly backup (PLAN 11.7): pg_dump of the VM database, 14 kept locally, plus an age-encrypted
# copy committed and pushed to the private backups repository.
# Needs AGE_RECIPIENT (public key) in .env or the environment, and a clone of the backups repo
# at $BACKUP_REPO (default: faultlines-backups in your Windows home). The private key stays in
# ~/.config/faultlines/age.key. Pushing uses Windows git (WSL git has no credentials).
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
dumps="${BACKUP_DIR:-$HOME/faultlines-dumps}"
winuser=$(cmd.exe /c "echo %USERNAME%" 2>/dev/null | tr -d '\r')
repo="${BACKUP_REPO:-/mnt/c/Users/$winuser/faultlines-backups}"
db="${BACKUP_DB:-faultlines}"
keep=14
recipient="${AGE_RECIPIENT:-$(grep -m1 '^AGE_RECIPIENT=' "$root/.env" | cut -d= -f2- | tr -d '\r')}"
[ -n "$recipient" ] || { echo "AGE_RECIPIENT is empty" >&2; exit 1; }

mkdir -p "$dumps"
name="$db-$(date -u +%Y%m%dT%H%M%SZ).dump"
pg_dump --format=custom --file="$dumps/$name" "$db"
ls -t "$dumps"/"$db"-*.dump | tail -n +$((keep + 1)) | xargs -r rm --
echo "dump: $dumps/$name ($(du -h "$dumps/$name" | cut -f1))"

[ -d "$repo/.git" ] || { echo "no backups repository at $repo: encrypted copy skipped" >&2; exit 0; }
age -r "$recipient" -o "$dumps/$name.age" "$dumps/$name"
# GitHub refuses files over 100 MB, so big dumps become 90 MB parts (cat them, then age -d)
if [ "$(stat -c %s "$dumps/$name.age")" -gt $((90 * 1024 * 1024)) ]; then
  split -b 90M -d "$dumps/$name.age" "$repo/$name.age.part"
else
  cp "$dumps/$name.age" "$repo/$name.age"
fi
rm "$dumps/$name.age"
(
  cd "$repo"
  ls -1 | sed -E 's/\.part[0-9]+$//' | sort -u | head -n -"$keep" |
    while read -r old; do git rm -q --ignore-unmatch -- "$old" "$old".part*; done
)
win=$(wslpath -w "$repo")
git.exe -C "$win" add -A
git.exe -C "$win" commit -q -m "backup $name" || true
git.exe -C "$win" push -q origin HEAD
echo "encrypted copy pushed to the backups repository"
