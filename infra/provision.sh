#!/usr/bin/env bash
# Provisions the Fault Lines VM (WSL2 Ubuntu). Idempotent: a second run reports "changes: 0".
# Usage: sudo bash infra/provision.sh
set -euo pipefail

PG=16
NODE_VERSION=26.14.0
NODE_SHA=9d71dc178e15eb59247e7acfc863b1ad501d0c8feffbec81ff775d43cfb0e8f1
DBMATE_VERSION=2.38.2
DBMATE_SHA=4c6059e4e52558605d39e8c8075f3b15f96cac293043c0c71bb464d8950f235c
GITLEAKS_VERSION=8.30.1
GITLEAKS_SHA=551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb
TERRAFORM_VERSION=1.17.2
TERRAFORM_SHA=e6f16b2f0b137ee5729caa8c4e79a3bae4ee261acd198a1fcfa8584a6296605b
UV_VERSION=0.13.10

[ "$(id -u)" -eq 0 ] || { echo "run with sudo: sudo bash infra/provision.sh" >&2; exit 1; }
DEV_USER=${SUDO_USER:-}
[ -n "$DEV_USER" ] && [ "$DEV_USER" != root ] || { echo "SUDO_USER must be your normal user" >&2; exit 1; }
DEV_HOME=$(getent passwd "$DEV_USER" | cut -d: -f6)
export DEBIAN_FRONTEND=noninteractive
CHANGES=0
changed() { CHANGES=$((CHANGES + 1)); echo "changed: $*"; }
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

apt_install() {
  local missing=() p
  for p in "$@"; do
    dpkg-query -W -f='${Status}' "$p" 2>/dev/null | grep -q 'ok installed' || missing+=("$p")
  done
  [ ${#missing[@]} -eq 0 ] && return 0
  apt-get update -qq
  apt-get install -y -qq --no-install-recommends "${missing[@]}" >/dev/null
  changed "apt: ${missing[*]}"
}

# write_if_different <path> <content>; returns 0 only when it wrote
write_if_different() {
  [ -f "$1" ] && [ "$(cat "$1")" = "$2" ] && return 1
  printf '%s\n' "$2" >"$1"
  changed "$1"
}

fetch() { # fetch <url> <sha256> <dest>
  curl -fsSL --retry 3 -o "$3" "$1"
  echo "$2  $3" | sha256sum -c --quiet -
}

service_do() { # service_do <action> <name>
  if [ -d /run/systemd/system ]; then systemctl "$1" "$2"; else service "$2" "$1" >/dev/null; fi
}

# --- apt packages -------------------------------------------------------------
apt_install ca-certificates curl unzip xz-utils zstd make build-essential git age redis-server

# --- PostgreSQL (PGDG repository: Ubuntu ships a newer major than the plan's 16) ---
install -d /etc/apt/keyrings
if [ ! -s /etc/apt/keyrings/pgdg.asc ]; then
  curl -fsSL -o "$TMP/pgdg.asc" https://www.postgresql.org/media/keys/ACCC4CF8.asc
  install -m 644 "$TMP/pgdg.asc" /etc/apt/keyrings/pgdg.asc
  changed "pgdg key"
fi
CODENAME=$(. /etc/os-release && echo "$VERSION_CODENAME")
if write_if_different /etc/apt/sources.list.d/pgdg.list \
  "deb [signed-by=/etc/apt/keyrings/pgdg.asc] https://apt.postgresql.org/pub/repos/apt $CODENAME-pgdg main"; then
  apt-get update -qq
fi
apt_install "postgresql-$PG" "postgresql-$PG-pgvector"

if write_if_different "/etc/postgresql/$PG/main/conf.d/faultlines.conf" \
  "listen_addresses = 'localhost'
port = 5432"; then
  service_do restart postgresql
fi

# --- Redis --------------------------------------------------------------------
REDIS_CHANGED=0
if write_if_different /etc/redis/faultlines.conf \
  "bind 127.0.0.1
maxmemory 512mb
maxmemory-policy allkeys-lru"; then REDIS_CHANGED=1; fi
if ! grep -qx 'include /etc/redis/faultlines.conf' /etc/redis/redis.conf; then
  echo 'include /etc/redis/faultlines.conf' >>/etc/redis/redis.conf
  changed "redis include"
  REDIS_CHANGED=1
fi
chmod 644 /etc/redis/faultlines.conf

if [ -d /run/systemd/system ]; then
  for s in postgresql redis-server; do
    systemctl is-enabled --quiet "$s" || { systemctl enable --quiet "$s"; changed "enable $s"; }
  done
fi
service_do start postgresql
if [ "$REDIS_CHANGED" -eq 1 ]; then service_do restart redis-server; else service_do start redis-server; fi

# --- database and roles -------------------------------------------------------
sql() { runuser -u postgres -- psql -v ON_ERROR_STOP=1 -qtAX "$@"; }
for _ in $(seq 30); do sql -c 'select 1' >/dev/null 2>&1 && break; sleep 1; done

has_role() { [ "$(sql -c "select 1 from pg_roles where rolname = '$1'")" = 1 ]; }

# Local admin role for the dev user (peer auth over the socket); superuser only inside this VM.
has_role "$DEV_USER" || { sql -c "create role \"$DEV_USER\" login superuser"; changed "role $DEV_USER"; }

SECRETS="$DEV_HOME/.config/faultlines/db.env"
install -d -o "$DEV_USER" -g "$(id -gn "$DEV_USER")" -m 700 "$DEV_HOME/.config" "$DEV_HOME/.config/faultlines"
for role in collector analysis readonly; do
  has_role "$role" && continue
  pw=$(head -c 24 /dev/urandom | od -An -tx1 | tr -d ' \n')
  # password goes through stdin so it never appears in the process list
  echo "create role $role login password '$pw';" | sql
  (umask 077 && echo "${role^^}_URL=postgresql://$role:$pw@127.0.0.1:5432/faultlines" >>"$SECRETS")
  chown "$DEV_USER" "$SECRETS"
  changed "role $role"
done

if [ "$(sql -c "select 1 from pg_database where datname = 'faultlines'")" != 1 ]; then
  sql -c "create database faultlines owner \"$DEV_USER\""
  changed "database faultlines"
fi
if [ "$(sql -d faultlines -c "select 1 from pg_extension where extname = 'vector'")" != 1 ]; then
  sql -d faultlines -c 'create extension vector'
  changed "extension vector"
fi
# Table-level grants for collector and analysis arrive with the migrations (step 2.2).
if [ "$(sql -d faultlines -c "select count(*) from pg_default_acl")" = 0 ]; then
  sql -d faultlines -c "grant usage on schema public to collector, analysis, readonly;
    alter default privileges for role \"$DEV_USER\" in schema public grant select on tables to readonly"
  changed "default privileges"
fi

# --- pinned binaries ------------------------------------------------------------
if [ "$(/usr/local/bin/node --version 2>/dev/null || true)" != "v$NODE_VERSION" ]; then
  fetch "https://nodejs.org/dist/v$NODE_VERSION/node-v$NODE_VERSION-linux-x64.tar.xz" "$NODE_SHA" "$TMP/node.tar.xz"
  rm -rf /usr/local/lib/nodejs
  install -d /usr/local/lib/nodejs
  tar -xJf "$TMP/node.tar.xz" -C /usr/local/lib/nodejs --strip-components=1 --no-same-owner
  for b in node npm npx; do ln -sf "/usr/local/lib/nodejs/bin/$b" "/usr/local/bin/$b"; done
  changed "node $NODE_VERSION"
fi
if ! /usr/local/bin/dbmate --version 2>/dev/null | grep -qF "$DBMATE_VERSION"; then
  fetch "https://github.com/amacneil/dbmate/releases/download/v$DBMATE_VERSION/dbmate-linux-amd64" "$DBMATE_SHA" "$TMP/dbmate"
  install -m 755 "$TMP/dbmate" /usr/local/bin/dbmate
  changed "dbmate $DBMATE_VERSION"
fi
if [ "$(/usr/local/bin/gitleaks version 2>/dev/null || true)" != "$GITLEAKS_VERSION" ]; then
  fetch "https://github.com/gitleaks/gitleaks/releases/download/v$GITLEAKS_VERSION/gitleaks_${GITLEAKS_VERSION}_linux_x64.tar.gz" "$GITLEAKS_SHA" "$TMP/gitleaks.tar.gz"
  tar -xzf "$TMP/gitleaks.tar.gz" -C /usr/local/bin --no-same-owner gitleaks
  changed "gitleaks $GITLEAKS_VERSION"
fi
if ! /usr/local/bin/terraform version 2>/dev/null | grep -qF "v$TERRAFORM_VERSION"; then
  fetch "https://releases.hashicorp.com/terraform/$TERRAFORM_VERSION/terraform_${TERRAFORM_VERSION}_linux_amd64.zip" "$TERRAFORM_SHA" "$TMP/terraform.zip"
  unzip -qo "$TMP/terraform.zip" terraform -d /usr/local/bin
  changed "terraform $TERRAFORM_VERSION"
fi
if [ ! -x "$DEV_HOME/.local/bin/uv" ]; then
  runuser -u "$DEV_USER" -- env HOME="$DEV_HOME" sh -c "curl -LsSf https://astral.sh/uv/$UV_VERSION/install.sh | sh"
  changed "uv $UV_VERSION"
fi

# --- checks -------------------------------------------------------------------
echo "pgvector: $(sql -d faultlines -c "select extversion from pg_extension where extname = 'vector'")"
echo "redis: $(redis-cli -h 127.0.0.1 ping)"
SMI=$(command -v nvidia-smi || echo /usr/lib/wsl/lib/nvidia-smi)
if [ -x "$SMI" ]; then "$SMI" -L; else echo "WARNING: nvidia-smi not found; no CUDA in this VM" >&2; fi
echo "changes: $CHANGES"
