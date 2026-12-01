# Fault Lines: execution guide for an autonomous agent

This guide turns [PLAN.md](PLAN.md) (v3) into ordered, checkable steps for a Claude agent working with as little human input as possible. **PLAN.md is the specification; this guide is the order of work.** Where they seem to disagree, PLAN.md wins; log the conflict in `docs/decisions.md` and continue.

---

## Part A. Operating rules for the agent (read every session)

### A1. Start of every session

1. Read `docs/PROGRESS.md` (the step checklist), the last 30 lines of `docs/decisions.md`, then this guide's next unchecked step and the PLAN.md sections it cites.
2. Run `make check` (lint, types, tests). If it is red, fix that first.
3. Work the next unchecked step whose dependencies are done. Independent steps may run while long jobs (backfill, GPU queue) run in the background.

### A2. Definition of a finished step

A step is checked off in `docs/PROGRESS.md` only when **every acceptance check listed for it passes and its output exists**. Then: one git commit `step <id>: <summary>`, push to `main` (CI must pass), and one line in `docs/decisions.md` for any choice made.

### A3. Honesty rules (never break)

- **Never invent, round up or estimate a result and present it as measured.** Every number in docs comes from a committed script and output file.
- **Never edit `docs/preregistration.md` after its commit** (step 1.0). Changes after that go in `docs/deviations.md` with the reason, and the results page lists them.
- **Never look at sealed test-set labels** until step 7.1. Never use test items to tune anything.
- **Never label data that the plan says a human labels.** The agent builds the labelling tool; the human labels.
- If a gate fails, follow its pre-written fallback (PLAN.md sections 4 and 19). Do not lower thresholds.

### A4. Safety and money rules (never break)

- **Never enter or ask for a payment card.** If any sign-up or service asks for one, stop that path and use the plan's fallback.
- **Never create accounts, enter passwords or approve OAuth screens.** Those are human steps (H-steps). The human puts tokens in `.env` (git-ignored) or runs the login command.
- **Never commit secrets.** gitleaks runs in pre-commit and CI.
- Respect robots.txt, rate limits (≤1 req/s per host, ≤5 req/s total) and the user agent string in `.env.example`.
- **The first public deployment of the site and the first deploy of the Worker** are H-steps (publishing). After the human approves once, later deploys of the same targets run without asking.
- Changing Windows scheduled tasks or system settings is an H-step.

### A5. When stuck

Try at most two different approaches. If still blocked: write the blocker in `docs/blockers.md` (what, tried, needed), mark the step `[!]` in PROGRESS, and continue with the next independent step. Batch all human questions into **one** message at the next H-step, never one at a time.

### A6. Environment conventions

- Project root: the repository folder on Windows, visible in WSL under `/mnt/c/...`. **Python, Postgres, Redis, GPU jobs and the LLM run inside WSL2 Ubuntu**; Node, Wrangler and Next.js may run in either.
- Python 3.12 via `uv`; torch from the `cu128` index pinned in `pyproject.toml`.
- Every script is idempotent and resumable. Long jobs go through the job queue (PLAN 11.3) once it exists.
- `make` targets are the only documented entry points (`make check`, `make backfill`, `make sync`, `make assistant`, `make reproduce`…).

---

## Part B. Human checkpoints (everything the agent cannot do)

| ID | When | What the human does | Est. time |
|---|---|---|---|
| H1 | Step 0.2 | Create accounts with **no card**: GitHub repos `fault-lines` (public) and `fault-lines-backups` (private), Neon, Cloudflare, Vercel. Put tokens in `.env` as listed in `.env.example`; run `wrangler login`, `gh auth login`, `vercel login`. Answer PLAN open questions 1, 2, 5 (3, 4, 6 decided: public repo, WSL2 default, Redis kept) | 45 min |
| H2 | Step 0.3 | If WSL2 Ubuntu is not installed: run `wsl --install -d Ubuntu-24.04` in an admin terminal and reboot. Install VirtualBox only if you want the G9 test | 20 min |
| H3 | Step 1.5 | Check 30 keyword hits in the labelling tool (G2) | 30 min |
| H4 | Steps 1.9, 2.9 | Approve the first Worker deploy and the first public site deploy | 2 min |
| H5 | Step 2.7 | Approve creating the Windows scheduled task for nightly `sync` | 2 min |
| H6 | Step 2.10 | Scroll the test page and pick patterns (A–D) and a design direction | 20 min |
| H7 | Steps 3.3, 3.8 | Label in the tool: dev 100 + stratum 100, then sealed test 200; 60-item relabel after ≥2 weeks | ~20 h total, in sessions |
| H8 | Step 5.2 | Verify the agent-drafted RAG eval set (100 questions with gold IDs) | 3 h |
| H9 | Step 5.4 | Hand-check 50 RAG answers and the 20 curated answers | 2 h |
| H10 | Step 7.6 | Show the finished project to ≥3 engineers; paste feedback into `docs/feedback.md` | your time |

The agent sends **one** message per H-step listing exactly what to do, with the command or URL, then continues with independent steps while waiting.

---

## Part C. Steps

Each step lists **Do** (actions), **Out** (files), **Check** (acceptance). PLAN sections in brackets.

### Phase 0. Setup

**0.1 Project root and repository** [PLAN 17]
- Do: in the project root (A6), `git init`; move PLAN.md, REVIEW.md, REVIEW-v2.md and this guide from the root into `docs/`, and `founder/` (the idea-selection board memos) into `docs/history/founder/`; create the layout in PLAN 17; `.gitignore` (data/raw, .env, *.tfstate*, models/, node_modules, .venv); `.env.example` with every variable name and the user agent `FaultLinesResearch/0.1 (+https://github.com/<user>/fault-lines)`; `docs/PROGRESS.md` with every step ID below as an unchecked box; empty `docs/decisions.md`, `docs/blockers.md`, `docs/deviations.md`.
- Check: `git status` clean after the first commit; PROGRESS lists all steps.

**0.2 Accounts (H1)**
- Do: send the H1 message; continue 0.3–0.5 meanwhile. When tokens arrive, write `docs/accounts.md` (account names and plans, **no secrets**) and push.
- Check: `gh repo view` shows the public repo; `wrangler whoami` works; `psql "$NEON_URL" -c 'select 1'` works; `vercel whoami` works. Record G6 (whether any card was asked) as reported by the human.

**0.3 VM provisioning (the VM showcase)** [PLAN 12]
- Do: write `infra/provision.sh` (idempotent): apt packages, PostgreSQL 16 + pgvector, Redis (bound to 127.0.0.1, `maxmemory 512mb`, `allkeys-lru`), uv, Node LTS, dbmate, Terraform, gitleaks, `age`; create DB `faultlines` and roles `collector`, `analysis`, `readonly`; CUDA check. Write `infra/README.md`. Run it in WSL twice.
- Check: the second run changes nothing; `psql -c "select extversion from pg_extension where extname='vector'"` returns a version; `redis-cli ping` returns PONG; `nvidia-smi` inside WSL lists the NVIDIA GPU.

**0.4 Python and CI scaffold** [PLAN 15]
- Do: `pyproject.toml` (uv, Python 3.12; torch from `https://download.pytorch.org/whl/cu128`, pinned; ruff, mypy, pytest); `Makefile` with `check`; pre-commit with ruff + gitleaks; `.github/workflows/ci.yml` on `pull_request` and `push`, no secrets: lint, types, tests, gitleaks, frontend build (once it exists); a `concurrency` group.
- Check: `make check` green locally; CI green on GitHub.

**0.5 G5 toolchain test** [PLAN 4]
- Do: `scripts/g5_torch.py` trains a tiny model for 100 steps on CUDA; install llama.cpp (CUDA build) or Ollama in WSL; pull a 7B–8B instruction model in 4-bit **whose licence permits this use (record it)**; `scripts/g5_llm_bench.py` measures updates/minute with batched decoding on 200 synthetic status updates.
- Out: G5 section of `docs/week1-gate.md`.
- Check: torch reports device `cuda` and the loss decreases; throughput recorded.

### Phase 1. Week-1 gate (thresholds already fixed)

**1.0 Pre-registration** [PLAN 10, 4, 8.2, 8.3, 14]
- Do: write `docs/preregistration.md` with all gate thresholds, the window-choice rule, splits, models, metrics, null model, BH rule and label protocol, copied from PLAN.md. Commit it alone.
- Check: this commit precedes every step that computes G2, G3 or model results; its hash is recorded in PROGRESS.

**1.1 Candidate service list** [PLAN 3.2, 3.5]
- Do: compile ~300 candidates (~30 upstream, rest downstream) with status URL, platform (probe `/api/v2/status.json` for Statuspage), robots.txt verdict and terms note. Drop disallowed hosts. Write `data/services.candidates.csv`.
- Check: every row has a platform and robots verdict; the upstream group includes GCP and AWS.

**1.2 History depth probe (G1)** [PLAN 3.1]
- Do: `collector/probe_history.py` pages `history.json` (rate-limited) to find each Statuspage service's earliest incident; check whether `api/v2/incidents.json` embeds updates and whether a backfill flag exists.
- Out: `data/history_depth.csv`; G1 section.
- Check: number of services with ≥2 years history reported; both PLAN 20 items resolved in `decisions.md`.

**1.3 Cloud sources (G1)** [PLAN 3.1]
- Do: probes for Google Cloud `incidents.json` and the chosen AWS Health Dashboard history source; measure depth; name the AWS source in `decisions.md`.
- Check: both have a recorded depth, or the fallback is logged.

**1.4 Pilot backfill**
- Do: minimal `pilot` schema in the VM; fetch full history for ~30 upstream + ~50 downstream services.
- Check: row counts per service logged; number of 429 responses recorded.

**1.5 Labelling tool v0 + G2** [PLAN 8.1]
- Do: build `tools/labeller/` (FastAPI + one HTML page, localhost only): shows one update; fields `upstream_named` (searchable provider list + `unknown` + `none`) and `stated_start_at`; keyboard shortcuts; writes `label` rows with `labeller`, `round`, `split`. Run the keyword pass on pilot data; queue 30 random hits for H3.
- Check: tool runs locally; after H3, G2 count and manual precision recorded.

**1.6 G3 signal test** [PLAN 8.2, 4]
- Do: implement clustering and the 8.2 test (binary hits, every whole-week shift ≥4 weeks, binomial or beta-binomial tail, dispersion test) in `analysis/deps/`. First unit-test on synthetic data (a planted dependency is recovered; independent series give ≈5% false positives). Then run the seeded sample of 20 upstream clusters from 2019–2023.
- Check: tests pass; G3 p-value and effect size recorded; pass/fail stated.

**1.7 G8 prior work**
- Do: search IsDown, StatusGator, papers and GitHub; write `docs/prior-work.md` with links and differences.
- Check: ≥5 sources and an explicit statement of how this project differs.

**1.8 G9 VirtualBox (only if H2 installed it)**
- Do: `infra/Vagrantfile` reusing `provision.sh`; benchmark a Postgres insert/query workload against WSL.
- Check: result recorded; otherwise log "G9 skipped, WSL2 default".

**1.9 G10 Worker CPU test** [PLAN 7]
- Do: minimal Worker that fetches one shard of 25 pilot services with ETags and parses changed feeds; deploy under a test name **after H4 approval**; trigger 50 runs; read CPU time from Workers logs or analytics.
- Check: p95 CPU ms recorded; if >10 ms, retry with 15 services; else follow the fallback.

**1.10 Gate decision**
- Do: complete `docs/week1-gate.md` (G1–G10 numbers, pass/fail, decisions per PLAN 4); update PROGRESS; send the human a 5-line summary (no question unless a gate says stop).
- Check: every gate has a number and a decision. If G1 < 80: stop and wait for the human. If G3 fails: continue with the fallback product (PLAN 19.1).

### Phase 2. Foundation

**2.1 Final service list + aliases** [PLAN 3.2]
- Do: apply the inclusion rules; write `data/services.csv` and `data/provider_alias.csv`; commit before analysis and record the commit hash.
- Check: counts by role; aliases cover every upstream name variant seen in pilot keyword hits.

**2.2 Schema and migrations** [PLAN 6, 6.3]
- Do: dbmate migrations for every table in PLAN 6.1, including `change_seq` set on insert and on content-hash change, UUIDv5 keys, `available_at`, `job`, `release` and materialised-view stubs; apply to the VM, then to Neon from the laptop (later through CI).
- Check: migrations go up, down and up again on a scratch DB; editing a row increases its `change_seq`.

**2.3 Python adapters and normaliser** [PLAN 3.4, 7]
- Do: Statuspage, GCP and AWS adapters; a normaliser to canonical JSON; pydantic validation; quarantine; fixtures saved from real responses (including malformed ones); golden normalised outputs.
- Check: adapter and golden tests pass.

**2.4 Full backfill** [PLAN 7]
- Do: resumable `make backfill` into the VM (rate limits, per-service checkpoints); raw responses compressed under `data/raw/`; versions only on hash change.
- Check: per-service counts within 2% of `history_depth.csv`; measured DB sizes written to `docs/capacity.md` (replacing PLAN 6.2 estimates).

**2.5 Worker collector** [PLAN 5, 7, 11]
- Do: `worker/` in TypeScript: a normaliser passing the **same golden files**; zod validation; sharding (`*/3` cron, 10 shards); KV host state (ETag, hash, breaker); timeouts, jittered retries, circuit breaker; Neon upsert through its HTTP driver (natural keys, `change_seq`); snapshot builder from changed feeds + previous snapshot + latest release aggregates; versioned KV keys + `latest` pointer; `/v1/*` API with `schemaVersion` and cache headers; daily prune (>13 months); daily keep-alive call; structured logs; one `ingest_run` row per run. Tests with vitest + Miniflare.
- Check: golden parity passes in CI; a local Miniflare run produces a valid snapshot; after deploy (approved in H4), 2 hours of observation show every shard ran, CPU p95 within limit and a correct freshness endpoint.

**2.6 Neon seed**
- Do: one-off `make neon-seed` loads 12 months from the VM using canonical normaliser output and the `collector` role.
- Check: Neon and VM row counts match for the window; Neon size recorded (under the 600 MB alarm).

**2.7 `sync` skeleton and scheduling** [PLAN 5, 12]
- Do: `make sync`: pull by `change_seq` (100-row overlap), placeholders for later stages, `release` row written last; `infra/nightly.sh` with the 20-hour skip rule; a Windows Task Scheduler entry running `wsl.exe -d Ubuntu-24.04 -- <path>/infra/nightly.sh` **after H5 approval**.
- Check: an edit in Neon appears in the VM after a pull; the task shows in `schtasks /query`; a nightly log is written.

**2.8 Backups and restore** [PLAN 11.7]
- Do: nightly `pg_dump` (14 kept) plus an `age`-encrypted copy pushed to the private `fault-lines-backups` repo; `make restore-test` restores into a scratch DB and compares row counts.
- Check: one restore test passes; restore time recorded in `docs/capacity.md` as the measured RTO.

**2.9 Bare site** [PLAN 13]
- Do: Next.js app (TypeScript strict) with one page showing `/v1/freshness` and open incidents from the Worker; content-hashed assets; deploy to Vercel **after H4 approval**.
- Check: the live URL shows real data; Lighthouse report saved.

**2.10 Scroll test page + design direction** [PLAN 13.2]
- Do: use the design skills available in the session (design direction, design system, motion) to propose palette, type and layout; build `/lab` with patterns A–D on placeholder data, one scroll driver (Lenis + ScrollTrigger), a reduced-motion path and frame-time tiers; prototype glass + fluid on the integrated GPU (force it in the browser) and record fps.
- Check: fps on the integrated and NVIDIA GPUs recorded; reduced motion verified; then **H6**: the human picks.

**2.11 Terraform** [PLAN 12]
- Do: `infra/terraform/` for GitHub repo settings and secrets, the Vercel project and env vars, and the Cloudflare Worker, cron and KV; state local, `age`-encrypted backup.
- Check: `terraform plan` shows no changes after import/apply.

**2.12 Daily Actions job** [PLAN 5, 11.5]
- Do: workflow (daily schedule + `workflow_dispatch`, `concurrency` group): read Neon with the read-only role, build the public derived snapshot (no full text) as a release asset with its hash, compute the p95 freshness SLO, open an issue on breach.
- Check: one manual run produces the asset and the SLO number.

### Phase 3. Labels and extraction

**3.1 Labelling guide.** Write `docs/labelling-guide.md` with definitions, 15 worked examples and edge cases. Check: covers `unknown` vs `none`, a provider mentioning itself, and regional names.

**3.2 Samples.** Seeded sampling into `dev` (100), `stratum` (100 random non-keyword) and `test` (200: oversampled keyword hits + random); test IDs stored only as hashes in `data/test_ids.sha256`. Check: no overlap between sets; seed recorded.

**3.3 Human labelling round 1 (H7).** Dev + stratum first, then test. The tool keeps test labels out of all exports until step 7.1. Check: counts complete.

**3.4 Job queue** [PLAN 11.3]. `job` table worker with `SKIP LOCKED`, leases, heartbeats, retries and a `failed` state; `make jobs-status`. Check: a killed worker's job is reclaimed after its lease expires.

**3.5 Prompt + G4** [PLAN 8.1]. JSON-schema prompt v1; run on dev; iterate on dev only; record G4. Check: G4 recorded; prompt version committed; results cached by content hash.

**3.6 Distillation set via the queue.** Select 5k–10k updates (all prefilter hits + a random stratum, excluding test IDs); the LLM labels them through the queue; check the ≤60 GPU-hour budget. Check: budget formula output recorded; job failures under 1%.

**3.7 PyTorch classifier (component 1).** Fine-tune a MiniLM-size encoder on the distillation labels; evaluate on dev; run over the full corpus through the queue; measure prefilter recall on dev + stratum. Check: model card in `docs/models.md`; corpus-wide extractions stored with the model revision.

**3.8 Relabel round 2 (H7).** At least 2 weeks after round 1: 60 items, blind, `round = 2`; compute agreement. Check: Cohen's kappa recorded.

### Phase 4. Analysis

**4.1 Event clustering + shock bins** [PLAN 3.4, 8.2]. Check: tests on hand-made sequences pass; shock bins listed.

**4.2 Window choice.** AUC of provider-stated pairs per W on 2017–2023; freeze W in `decisions.md`. Check: AUC table saved.

**4.3 Dependency map.** All-years BH map at the frozen W; 2024–2026 validation against stated pairs; 20 hand-checked edges (the agent researches public documentation and cites sources in `docs/edge-checks.md`); per-period descriptive maps; calibration on real shifted series. Check: m, edge count, agreement and calibration FDR recorded; edges written to `dependency_edge` with a `release_id`.

**4.4 Duration features + leakage tests** [PLAN 3.4, 8.3, 15]. `history_as_of` helper; first-update features; pinned bge-small embeddings through the queue; leakage tests, including a planted future resolution. Check: leakage tests pass and run in CI.

**4.5 Duration models.** Provider median, XGBoost AFT, PyTorch hazard net (component 2; 30 bins to 14 days); train ≤2023, validate 2024, test 2025–2026; metrics per PLAN 8.3. Check: all three reported in `docs/results-draft.md`, including losses.

**4.6 Serving export.** XGBoost trees to JSON; Worker evaluator with a parity test (matches Python within 1e-6); hazard-net predictions for open incidents at each `sync`. Check: parity test passes.

**4.7 Materialised views + release publish.** Per-service stats against each service's own trailing 12-month baseline; edge summaries; `sync` publishes derived tables and the release asset (models, aggregates). Check: the Worker picks up the new release (visible in `/v1/freshness`).

### Phase 5. RAG and backend essentials

**5.1 Corpus and indexes.** Chunks; bge-small embeddings through the queue; HNSW + GIN in the VM. Check: index sizes recorded.

**5.2 Retrieval + eval set.** Hybrid full-text + vector retrieval with reciprocal rank fusion; UI date filters; the agent drafts 100 eval questions with gold IDs from the data, then **H8** verifies them. Check: recall@5 on the verified set.

**5.3 Generation + Redis cache** [PLAN 9, 11.1]. The local LLM answers with citations and abstains when evidence is missing; Redis cache-aside keyed by question hash + filters + `release_id`, TTL 7 days. Check: citation validity and abstention measured; a new release never returns an old cached answer; hit/miss metrics logged.

**5.4 Security + faithfulness.** 10 prompt-injection tests; escaped rendering; personal-name filter; **H9** checks 50 answers and the 20 curated answers. Check: all injection tests pass; faithfulness recorded.

**5.5 Live assistant default.** "Is it upstream now?" endpoint in the Worker; 20 curated precomputed answers; a 6-month static keyword index built daily. Check: endpoints return valid schema; the assistant page loads the index lazily.

**5.6 Observability, SLO, capacity, ADRs** [PLAN 11.5, 11.8, 11.10]. Status panel; metrics queries; `docs/capacity.md` filled with measured numbers against limits; ADRs written. Check: every row in PLAN 11.8 has a measured value.

### Phase 6. Frontend build-out

**6.1 Home story.** Pattern B as a React Three Fiber scene replaying a **provider-stated** cascade (chosen from the data, with links); pattern D result reveals; pattern A only if picked in H6; one scroll driver. Check: works with reduced motion; text visible before 3D loads.

**6.2 Live map, assistant, methods, service pages** (in cut order). Check: every chart has a table; the map has a text list.

**6.3 Performance and tiers.** Frame-time tiers, DPR caps, phone image sequence ≤2 MB, budgets from PLAN 13.3. Check: Lighthouse CI thresholds pass; fps on the integrated and NVIDIA GPUs recorded.

**6.4 Accessibility.** Keyboard, focus, contrast (WCAG 2.2 AA). Check: axe/Lighthouse report saved with zero serious issues.

### Phase 7. Hardening and release

**7.1 Sealed test scoring.** Unseal test labels; score extraction once (LLM, PyTorch classifier, regex). Check: numbers recorded once; any rerun logged in `deviations.md`.

**7.2 Prospective duration test.** Score incidents collected live since launch. Check: recorded with its sample size.

**7.3 Results page and README.** Every metric in PLAN 14 with baselines, losses, deviations, limitations and the preregistration hash; README leads with the project's main results. Check: every number links to the script and output that produced it.

**7.4 `make reproduce`.** From the published derived snapshot to every reproducible headline number; RAG numbers marked builder-reproducible. Check: passes in a clean clone in WSL.

**7.5 Demo video and write-up.** Scripted Playwright capture of the site plus a terminal capture of the local assistant, about 2 minutes; one-page write-up. Check: both files in `docs/`.

**7.6 Feedback (H10).** Check: `docs/feedback.md` has ≥3 entries.

**7.7 Final audit.** Run PLAN section 1's definition of done as a checklist; gitleaks over full history; capacity against free limits; human confirms no card on any account. Check: every item ticked in PROGRESS.

---

## Part D. Kick-off prompt for the executing session

> You are executing the Fault Lines project. Follow `docs/EXECUTION-GUIDE.md` exactly, starting at the first unchecked step in `docs/PROGRESS.md`. Re-read Part A at the start of every session. `docs/PLAN.md` is the specification. Never break the honesty or money rules. Batch human questions into the listed H-steps. Commit after every completed step.
