#!/usr/bin/env bash
# Plan (never apply) the Worker cron stop with the real values from .env, printing only the
# summary: which resources change and the Plan: line. Run inside WSL: bash infra/tf-plan-cron-stop.sh
# Values are read by name (no sourcing; tr drops the CR a Windows editor leaves) and never echoed.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
val() { grep -m1 "^$1=" "$root/.env" | cut -d= -f2- | tr -d '\r' | sed -e 's/^"//' -e 's/"$//'; }
export CLOUDFLARE_API_TOKEN="$(val CLOUDFLARE_API_TOKEN)"
export TF_VAR_cloudflare_account_id="$(val CLOUDFLARE_ACCOUNT_ID)"
export TF_VAR_neon_collector_url="$(val NEON_COLLECTOR_URL)"
export TF_VAR_neon_readonly_url="$(val NEON_READONLY_URL)"
export VERCEL_API_TOKEN="$(val VERCEL_TOKEN)"
for v in CLOUDFLARE_API_TOKEN TF_VAR_cloudflare_account_id TF_VAR_neon_collector_url; do
  [ -n "${!v}" ] || { echo "$v is empty in .env" >&2; exit 1; }
done
cd "$root/infra/terraform"
terraform plan -no-color -input=false -lock=false \
  -target=cloudflare_workers_cron_trigger.collector -out=tfplan-cron-stop >/dev/null
terraform show -no-color tfplan-cron-stop |
  grep -E '^  # .* will be|^ +[-+~] +(cron|name) +=|^Plan:' || true
echo "saved: infra/terraform/tfplan-cron-stop (apply only with the builder's yes)"
