resource "github_repository" "fault_lines" {
  name                   = var.repository
  description            = "Which internet services go down together, from public status pages"
  visibility             = "public"
  has_issues             = true
  has_wiki               = false
  has_projects           = false
  delete_branch_on_merge = true
  archive_on_destroy     = true

  lifecycle {
    prevent_destroy = true
  }
}

resource "github_actions_secret" "neon_readonly_url" {
  repository      = github_repository.fault_lines.name
  secret_name     = "NEON_READONLY_URL"
  plaintext_value = var.neon_readonly_url
}

resource "cloudflare_workers_kv_namespace" "state" {
  account_id = var.cloudflare_account_id
  title      = "faultlines-state"
}

resource "cloudflare_workers_script" "collector" {
  account_id         = var.cloudflare_account_id
  script_name        = "faultlines-collector"
  main_module        = "index.js"
  compatibility_date = "2026-11-01"
  content            = file(var.worker_bundle)

  bindings = [
    {
      type         = "kv_namespace"
      name         = "KV"
      namespace_id = cloudflare_workers_kv_namespace.state.id
    },
    {
      type = "secret_text"
      name = "NEON_COLLECTOR_URL"
      text = var.neon_collector_url
    },
    {
      type = "plain_text"
      name = "USER_AGENT"
      text = "FaultLinesResearch/0.1 (+https://github.com/${var.github_owner}/${var.repository})"
    },
  ]
}

resource "cloudflare_workers_cron_trigger" "collector" {
  account_id  = var.cloudflare_account_id
  script_name = cloudflare_workers_script.collector.script_name
  schedules = [
    # stopped (G10 (a): Appwrite only); the script stays deployed, restore "* * * * *" to resume
  ]
}

resource "vercel_project" "web" {
  name      = "fault-lines"
  framework = "nextjs"
  # No git link and no root directory: Vercel's GitHub app is not installed, so `vercel deploy` runs from web/ with a token.
}

resource "vercel_project_environment_variable" "api_url" {
  project_id = vercel_project.web.id
  key        = "NEXT_PUBLIC_API_URL"
  sensitive  = false
  value      = local.api_url
  target     = ["production", "preview"]
}

resource "cloudflare_workers_script_subdomain" "collector" {
  account_id  = var.cloudflare_account_id
  script_name = cloudflare_workers_script.collector.script_name
  enabled     = true
}

locals {
  api_url = "https://${cloudflare_workers_script.collector.script_name}.${var.workers_subdomain}.workers.dev"
}

output "api_url" {
  value = local.api_url
}
