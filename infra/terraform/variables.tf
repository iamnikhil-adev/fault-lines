variable "github_owner" {
  type    = string
  default = "iamnikhil-adev"
}

variable "repository" {
  type    = string
  default = "fault-lines"
}

variable "cloudflare_account_id" {
  type        = string
  description = "Set with TF_VAR_cloudflare_account_id (the value is in .env)."
}

variable "neon_readonly_url" {
  type        = string
  sensitive   = true
  description = "Read-only Neon URL for the daily workflow; set with TF_VAR_neon_readonly_url."
}

variable "neon_collector_url" {
  type        = string
  sensitive   = true
  description = "Collector-role Neon URL for the Worker; set with TF_VAR_neon_collector_url."
}

variable "workers_subdomain" {
  type        = string
  default     = "faultlines"
  description = "The account's workers.dev subdomain (created once through the API)."
}

variable "worker_bundle" {
  type        = string
  default     = "../../worker/dist/index.js"
  description = "Output of `wrangler deploy --dry-run --outdir dist`."
}
