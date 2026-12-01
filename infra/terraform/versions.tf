terraform {
  required_version = ">= 1.9"
  required_providers {
    github = {
      source  = "integrations/github"
      version = "~> 6.13"
    }
    cloudflare = {
      source  = "cloudflare/cloudflare"
      version = "~> 5.29"
    }
    vercel = {
      source  = "vercel/vercel"
      version = "~> 5.29"
    }
  }
}

# Credentials come from the environment, never from files:
#   GITHUB_TOKEN, CLOUDFLARE_API_TOKEN, VERCEL_API_TOKEN
# State stays local (terraform.tfstate, git-ignored); infra/backup.sh keeps an encrypted copy.
provider "github" {
  owner = var.github_owner
}

provider "cloudflare" {}

provider "vercel" {}
