# Fault Lines

Which internet services go down together? Fault Lines collects the public incident histories of
about 250 status pages, measures which services' outages tend to follow another service's outage,
estimates how long an open incident will last, and answers questions about past incidents with
cited sources.

**Status: work in progress.** The collector, the database, the local assistant and the site are
built, and the first results exist. The pre-registered signal test (G3, `make g3-full`) found no
pooled link between upstream and downstream outages on the full load (p = 0.42, lift 1.06), so the
project continues as incident analytics, duration estimates and a cited assistant, not as a
dependency map; see [docs/week1-gate.md](docs/week1-gate.md). Duration models are reported in
[docs/results-draft.md](docs/results-draft.md), including where they lose to the baseline. The
hand-labelled sets and the sealed test have not been scored yet. The plan is in [docs/PLAN.md](docs/PLAN.md), the
decisions and open problems in [docs/decisions.md](docs/decisions.md), and per-step progress with
times in [docs/PROGRESS.md](docs/PROGRESS.md). The pre-registered thresholds were committed before
any analysis: [docs/preregistration.md](docs/preregistration.md).

## What runs where

| Part | Where | Notes |
|---|---|---|
| Live collector | Appwrite Cloud function (free plan) | polls all status pages once an hour (the free plan allows nothing faster); writes a public row the site reads and the same upserts to Neon |
| Backup collector and edge API | Cloudflare Worker (free plan) | 30 shards, one a minute; `/v1/freshness`, `/v1/open-incidents`; over its CPU limit on the free plan in a measured test, so kept as a backup, see [docs/host-options.md](docs/host-options.md) |
| Live site | Vercel (free plan) | static pages (live view, map, services, methods) reading the Appwrite row, with the Worker as fallback |
| Live raw window | Neon Postgres (free plan) | written by both collectors |
| Full history, analysis, models, LLM, assistant | a local Linux VM (WSL2) | Postgres 16 with pgvector, Redis, an 8 GB GPU |
| Daily dataset publication | GitHub Actions | derived snapshot as a release asset, freshness check |

Everything uses free plans; no account holds a payment card.

## What exists

- `collector/`: status-page adapters (Atlassian Statuspage, Google Cloud, AWS), the canonical
  normaliser shared with the Worker (byte-identical output, tested on shared fixtures), polite
  fetching (robots.txt, 1 request per second per host), resumable backfill, loader.
- `worker/`: the Cloudflare Worker (TypeScript).
- `analysis/`: event clustering, the week-shift dependency test, job queue, extraction with a
  local LLM, leakage guard for duration features, sync, daily job.
- `rag/`: chunks, embeddings (bge-small), hybrid search, cited answers with abstention.
- `tools/labeller/`: a local page for hand-labelling updates.
- `infra/`: VM provisioning, migrations, backups, Terraform.
- `web/`: the Next.js site.

## Working with it

Everything runs inside WSL2 Ubuntu; `make` targets are the entry points
(`make check`, `make migrate`, `make backfill`, `make load`, `make sync`, `make assistant`).
`make check` runs lint, types and tests. Secrets live in a git-ignored `.env` (see `.env.example`).

## Honest limits

- Status pages show only what companies choose to disclose; counts are of "disclosed incidents".
- A statistical association between two services' outages is not proof that one caused the other.
- Cloudflare hosts the live collector and is also a monitored provider; during a Cloudflare outage
  live data may have gaps that heal at the next run.

Licence: to be chosen by the author before the first release.
