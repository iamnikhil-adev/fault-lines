# Fault Lines

Which internet services go down together? Fault Lines collects the public incident histories of
about 250 status pages, measures which services' outages tend to follow another service's outage,
estimates how long an open incident will last, and answers questions about past incidents with
cited sources.

**Status: work in progress, with two pre-registered gates failed.**

- **G3 (is there an upstream-to-downstream signal?):** failed on the full load (p = 0.42, lift
  1.06). The project is therefore incident analytics, duration estimates and a cited assistant.
  The dependency map (65 edges of 6,188 pairs at a 5% false discovery rate, window 60 minutes) is exploratory,
  and several of its strongest edges join products of one company.
- **G4 (does the local model name the upstream?):** failed on the sealed test set, 77.1% recall
  against the 80% line (95.5% precision). The extraction used downstream is the model plus a
  gazetteer fallback that was not scored on the sealed test. A distilled classifier (bge-small)
  reaches 92.3% named recall on the dev set and has no sealed-test score.
- **Duration models:** the hazard net ranks best (C-index 0.650 against 0.610 for the provider
  median) but the gain is small, and the XGBoost AFT loses to the baseline on error and interval
  coverage.

All numbers, baselines and losses: [docs/results-draft.md](docs/results-draft.md) (each figure's command, script and output: [docs/results/SOURCES.md](docs/results/SOURCES.md)) and the site's
Results page (`web/app/results`). Retrieval is weak: recall@5 35.3% (24 of 68 checked questions),
with 20 of 20 unanswerable questions abstained and 32 of 36 sampled answers marked faithful
(question checks and marks were AI-assisted).
To reproduce: `gh release download research-20261211 --dir data/research`, then `make reproduce`. Not done: a published demo video. On the sealed test the classifier (82.6% recall), fallback and regex (80.7%) were scored once, after the model G4 was set on had failed at 77.1%.
The plan is in [docs/PLAN.md](docs/PLAN.md), decisions and open problems in
[docs/decisions.md](docs/decisions.md), deviations in [docs/deviations.md](docs/deviations.md),
per-step progress in [docs/PROGRESS.md](docs/PROGRESS.md), model cards in
[docs/models.md](docs/models.md). The pre-registered thresholds were committed before any
analysis: [docs/preregistration.md](docs/preregistration.md).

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
