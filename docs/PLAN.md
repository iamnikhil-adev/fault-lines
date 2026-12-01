# Fault Lines: project plan (v3)

A map of which internet services go down together, built from public status pages, with LLM extraction, an outage-duration model, a cited RAG assistant and a scroll-driven 3D web experience.

Status: plan only. Nothing is built. v3 fixes the findings in [REVIEW.md](REVIEW.md) (v1) and [REVIEW-v2.md](REVIEW-v2.md) (v2), and adds caching and backend essentials (section 11). Section 22 maps every finding to its fix. **[verified]** = checked on 2026-12-01; **[to verify]** items are listed in section 20, each with a rule.

---

## 1. Goal and definition of done

**Goal:** an end-to-end data and ML project: a real problem, measured results, and visible skill in AI/ML (PyTorch, LLMs, RAG), data science, SQL and databases, backend system design (VM, caching, queues, pipelines, infrastructure as code) and a high-end UI. Second audience: engineers asking "is it us or upstream, and how long will it last?".

**Done means:**

1. Public site on a free Vercel URL. **p95 data freshness ≤ 60 minutes over the last 30 days**; a stale banner whenever the newest snapshot is older than 90 minutes.
2. Public GitHub repository. Every headline number is reproducible with one command per stage **from the published derived snapshot** (section 15). Raw-to-snapshot commands are builder-only.
3. Results page and README with the pre-registered metrics (section 14), including losses, committed before analysis (commit hash cited).
4. A 2-minute demo video, showing the full local assistant, and a one-page write-up.
5. At least 3 engineers reviewed it; feedback recorded.
6. Total spend zero; no account anywhere has a payment card.

**Hard showcase items, never cut:** PyTorch (two components, section 8), local LLM, RAG, SQL/Postgres, a VM, caching at several layers, a job queue, one real-time 3D scroll scene (pattern B, section 13).

**Out of scope:** user accounts, alerts to users, a mobile app, paid hosting, custom domain, claims that one company caused another's outage, cross-company rankings, logos, commercial use, Kubernetes/Kafka/microservices (the load does not justify them; section 11.4).

---

## 2. Constraints

| Constraint | Value | Consequence |
|---|---|---|
| Money | Zero, no card, no risk of charges | Only services that cannot bill without a card |
| Machine | One Windows 11 Home machine with an 8 GB NVIDIA GPU and an integrated GPU | GPU work local; no Hyper-V Manager |
| Builder | One person | Hours per task and phase (section 18) |
| Time | **≈342 hours core.** At 20 h/week ≈ 17 weeks + 2 buffer; at 30 h/week ≈ 12 weeks + 1.5 buffer. Weekly hours: open question 1 | Calendar fixed once hours are known |
| Site hosting | Vercel Hobby: $0, capped, cannot buy more **[verified]**; non-commercial (personal-project use **[to verify]**) | Static pages; live data fetched from the edge API |
| Live collector | **Cloudflare Workers Free:** cron triggers (5 per account), 10 ms CPU per cron run, 50 subrequests per run, 15-minute wall clock, 100k requests/day **[verified]**; no card for Workers Free **[to verify at sign-up, G10]** | Collector is sharded (section 7) |
| Database | Neon Free: no card, 1 GB/project, 100 compute-hours/month, suspends after 5 idle minutes (fixed) **[verified]**; pauses, not bills, at the limit **[verified]** | Neon is write-only on the live path; visitors never touch it |
| GitHub Actions | Free on standard runners for public repos **[verified]**. Terms: not "part of a serverless application", only activity related to the project's production, testing, deployment or publication **[verified]**. Scheduled workflows disabled after 60 days without repo activity **[verified]** | Actions does CI and a **daily dataset publication** only; it never runs the live collector |

---

## 3. Data

### 3.1 Sources

- **Atlassian Statuspage:** `history.json?page=N` (3 months per page, back to the start; GitHub: January 2017) **[verified]**; `incidents/{id}.json` (one incident, all updates) **[verified]**; `api/v2/incidents.json` (latest 25–50) **[verified]**, may embed updates **[to verify; if so, the live path needs no per-incident fetches]**.
- **Big clouds (never cut):** Google Cloud `incidents.json`; AWS Health Dashboard history (JSON or RSS) **[source and depth named and checked in G1]**. Azure only if machine-readable.
- **Other platforms:** only if G1 shows fewer than 150 Statuspage services.
- **Corpus period:** January 2017 (or the start of a service's history) to the present.
- **Excluded:** scheduled maintenance; Internet Archive fallback.

### 3.2 Service list (committed before analysis)

- **Upstream (~30):** clouds, CDNs, DNS, payments, auth, messaging, observability, code hosting, package registries, AI APIs. Inclusion: ≥1 year machine-readable history.
- **Downstream (~120–220):** developer tools and SaaS. Inclusion: ≥2 years history, English.
- `provider_alias(alias, service_slug)` maps mentions ("AWS us-east-1", "our CDN provider Fastly"); unmapped → `unknown`.
- **Known limitation, stated publicly:** the live collector runs on Cloudflare, itself a monitored upstream. During a Cloudflare outage, live data may gap; history heals at the next run because status pages keep history.

### 3.3 RAG corpus extras

Postmortems linked from incident text only. Stored in the VM as excerpts with URL and licence note; the public site shows ≤300 characters plus a link.

### 3.4 Data traps and rules

| Trap | Rule |
|---|---|
| Backfill returns the **final edited** incident | Features for an incident use only its **first `incident_update`** (body, time, listed components). The scored incident's own `impact`, `title`, `resolved_at` and extracted start time are never features (enforced, section 15) |
| Other incidents' outcomes needed for history features | Read only through one helper, `history_as_of(service, as_of)`, which returns incidents with `available_at <= as_of` and treats any `resolved_at > as_of` as still open |
| Posted time ≠ start time | Duration target is time remaining from the first post (8.3). Stated start times are descriptive only |
| Backfilled (late-posted) incidents | Excluded if the platform flags them **[field to verify]**; otherwise excluded only if the first update was posted after, or within 5 minutes of, `resolved_at`. Provider timestamps only; no dependency on extraction |
| Edits seen live | Store a version only when the content hash changes, VM only |
| Time zones | UTC at ingestion; unparseable rows → `quarantine` |
| One event split into several incidents | Cluster a provider's incidents starting within 30 minutes; first-update components when present, else time alone |
| Severity vocabularies | Map to `none/minor/major/critical`; keep raw |
| Disclosure bias | Labelled "disclosed incidents"; each service compared only with its own trailing 12-month baseline (e.g. "2.1× its usual rate"); no rankings; biases stated in Methods |

### 3.5 Collection rules

robots.txt and terms checked per host while building the list; disallowing hosts dropped. ≤1 request/second per host and ≤5/second overall; conditional requests (ETag); exponential backoff with jitter; per-host circuit breaker (section 11.2). Generic user agent: project name + public repo URL (open question 5). Raw responses kept compressed in the VM, never published.

---

## 4. Week-1 gate (thresholds fixed now)

Week 1 may borrow half a buffer week. A throwaway **pilot backfill** (~30 upstreams + ~50 downstreams) runs on day 1.

| Check | Pass | If it fails |
|---|---|---|
| G1 Coverage | ≥80 Statuspage services with ≥2 years history; GCP + the named AWS source with ≥1 year | <80: stop and rethink; a cloud missing: map without it, stated |
| G2 Labels exist | ≥50 incidents naming an upstream (keyword pass + manual check of 30) | Validation relies on hand-checked edges only |
| G3 Signal | 20 major/critical upstream event clusters sampled with a fixed seed from 2019–2023; test as in 8.2; one-sided p < 0.05; effect size recorded | Fallback product (section 19) |
| G5 Toolchain | torch from the `cu128` index runs a training step on the NVIDIA GPU inside WSL2; local LLM throughput measured with batched decoding | CPU/smaller models |
| G6 Sign-ups | Neon, Vercel, GitHub, Cloudflare complete with no card requested | Replace that service; never enter a card |
| G8 Prior work | 2-hour search (IsDown, StatusGator, papers, GitHub) finds no public dependency map from status pages | State the difference, or lead with duration + RAG |
| G9 VM | VirtualBox + Vagrant Ubuntu runs Postgres at near-native speed beside WSL2 | WSL2 is the VM (section 12) |
| G10 Live collector | A Worker shard of 25 services fits in 10 ms CPU per run (measured over 50 runs, p95), with ETags | Smaller shards; if still over, collector runs from the laptop (freshness only while the laptop is on, stated) |
| G4 (week 2) | Local LLM recovers the named upstream on ≥80% of dev-set positives | Second model or regex + labels |
| G7 (stretch) | Card-free hosted LLM whose terms allow a public demo | Live default only (section 9) |

Output: `docs/week1-gate.md`.

---

## 5. Architecture

```
Cloudflare Worker (cron "*/3 * * * *": 10 shards × 25 services = all services every 30 min)
  1. load host state from KV: ETag, circuit-breaker state, last content hash
  2. conditional fetch per host (304 → skip); parse only changed feeds
  3. queue changed rows and run records in KV; flush them to Neon over its HTTP driver once per
     30-minute cycle (natural keys; change_seq bumped on edit). Live status does not wait for
     the flush; only the Neon history lags (decision 2026-12-02)
  4. update the live snapshot from: changed feeds + previous snapshot + the latest release
     aggregates (edges, per-provider history, tabular duration model) — no Neon reads
  5. write snapshot version to KV, then switch the `latest` pointer (atomic publish)
  6. serve GET /v1/* (open incidents, is-it-upstream-now, freshness) from edge cache

Neon Postgres (live raw window, 12 months; write-only on the live path)
      │ pull by change_seq
      ▼
Laptop: WSL2 Ubuntu (default VM; VirtualBox VM if G9 passes)
  Postgres 16 + pgvector + Redis = full-history source of truth, job queue, caches
  GPU jobs (PyTorch, local LLM, embeddings) in the same Linux environment
  `sync` (Windows Task Scheduler → wsl.exe nightly.sh; skipped if last run < 20 h):
     pull → queue jobs (extract, embed) → analysis → publish
  publish = derived tables to Neon (one transaction each) → `release` row written last
            → release asset on GitHub (models, aggregates, derived snapshot)
            → Worker picks up the new release on its next run

GitHub Actions: CI on push; daily job (publication of the project's dataset):
  builds the public derived snapshot from Neon, checks freshness SLO, opens an issue on breach

Vercel: static Next.js pages; live data fetched from the Worker API; all assets content-hashed
```

**Writers (one per table):** VM is the raw source of truth (backfill). Neon raw tables: only the Worker (plus a one-off 12-month seed using the Worker's normaliser contract and role). Derived tables: only `sync`. The VM pulls Neon by `change_seq` (100-row overlap, idempotent upsert, never mirrors deletes). Cross-database identity: natural keys or UUIDv5 from them; serial IDs never leave their database.

**Laptop off:** live incidents, "is it upstream now?" and the tabular duration estimate keep updating in the Worker. Edges, history aggregates and the text-based duration model age with their `release_id` date.

**Neon compute:** ~2 wakes/hour from Worker writes ≈ 2 × (≤1 min + 5 min idle) × 24 × 30 ≈ 144 awake hours ≈ 36 CU-hours at a pinned 0.25 CU; nightly sync + daily job ≈ 8 CU-hours ⇒ **≈44 of 100 [unit and pinning to verify]**. If a Neon write fails (including when paused), the Worker logs it and continues serving; the VM's monthly backfill top-up heals the gap. No automatic slowdown and no usage polling needed.

**Neon prune:** the Worker deletes raw rows older than 13 months once a day (first run after 03:00 UTC); `sync` then removes orphaned derived rows.

---

## 6. Database design

### 6.1 Tables (`timestamptz`, UTC; Neon = live subset, VM = everything)

- `service(slug PK, name, category, role[upstream|downstream], platform, status_url, included_at, source_status)`
- `provider_alias(alias PK, service_slug)`
- `incident(uid PK uuid5, service_slug, external_id, title, impact_raw, impact, created_at, resolved_at, backfilled, ingest_mode[backfill|live], first_seen_at, available_at, content_hash, change_seq)`
- `incident_update(uid PK uuid5, incident_uid, external_id, status, body, created_at, first_seen_at, available_at, content_hash, change_seq)`
- `incident_component(incident_uid, name)` from the first update where present
- `incident_version(incident_uid, fetched_at, content_hash, raw_jsonb)`: VM only, on hash change
- `event_cluster(uid, service_slug, start_at, end_at, method_version)` + members
- `extraction(update_uid, model, model_revision, prompt_version, upstream_named, stated_start_at, created_at)` unique `(update_uid, model_revision, prompt_version)`; Neon holds only the current version
- `label(update_uid, labeller, round, split[dev|test|stratum], fields_jsonb, created_at)` unique `(update_uid, labeller, round)`
- `dependency_edge(upstream_slug, downstream_slug, window_min, method_version, release_id, n_u, n_d, n_hits, p_null, p_value, q_value, lag_median_min, scope[all|period], period, stated_support)` key `(upstream_slug, downstream_slug, window_min, method_version, release_id, scope, period)`
- `duration_prediction(incident_uid, model_version, p10_min, p50_min, p90_min, predicted_at)`
- `chunk`, `embedding(chunk_uid, model_revision, vector halfvec(384))`: VM only
- `job(id, kind, payload_jsonb, status, attempts, lease_until, last_error, created_at)`: VM only (section 11.3)
- `ingest_run(id, shard, started_at, finished_at, hosts_ok, hosts_failed, hosts_skipped_breaker, rows_new, cpu_ms)`; `quarantine`; `release(release_id, created_at, data_cutoff, git_commit)` written last

`available_at` = provider `created_at` for backfilled rows; `first_seen_at` for live rows. `change_seq` comes from one sequence and is set to `nextval()` both on insert and in `ON CONFLICT DO UPDATE` when `content_hash` changes.

### 6.2 Storage (formula; alarm at 600 MB in Neon)

Neon 12-month window: ~250 services × ~150 incidents × ~5 updates ≈ 190k updates × ~600 B ≈ 115 MB + indexes ≈ 60 MB + incidents and derived ≈ 30 MB **⇒ ≈205 MB** (no vectors, versions, chunks or raw JSON). VM: everything else, estimated 3–5 GB. Measured sizes replace estimates in week 2.

### 6.3 Migrations

Plain SQL migrations (dbmate), applied by CI to Neon after tests pass and by `sync` to the VM; every migration is backward compatible for one release (add, backfill, then remove), so the Worker and `sync` never break mid-deploy.

---

## 7. Live collector (Worker) and backfill

- **Sharding:** services hashed into 10 shards of ≤25; the cron fires every 3 minutes and runs shard `(minute / 3) mod 10`, so each service is polled every 30 minutes and no run exceeds 50 subrequests (25 feed fetches + headroom for new-incident detail fetches; more new incidents defer to the next cycle).
- **Overlap:** shards are disjoint and upserts idempotent, so overlapping runs are harmless.
- **Shared normaliser contract:** the Worker (TypeScript) and backfill (Python) normalisers must produce byte-identical JSON on the same fixture set (golden-file tests in CI).
- **Validation at the boundary:** inbound JSON validated with zod (Worker) and pydantic (Python); invalid rows → `quarantine`.
- **Backfill (laptop):** page `history.json` and cloud sources into the VM; monthly top-up.

---

## 8. Models and analysis

### 8.1 LLM extraction + PyTorch distillation

- **Fields:** `upstream_named` (via `provider_alias`, or `unknown`) and `stated_start_at` (descriptive only). `stage` comes from the source `status` field.
- **LLM runs only on:** 5k–10k sampled updates for distillation (all regex/gazetteer hits + a random stratum) plus the dev and test sets. Budget: N ÷ measured batched throughput ≤ 60 GPU-hours, run as resumable jobs (section 11.3).
- **PyTorch component 1 (never cut):** a small classifier (MiniLM-size encoder, fine-tuned) trained on the LLM's labels, run over the whole corpus. Test-set items are excluded from its training data.
- **Labels:** guideline first. Dev set ~100 (G4, prompt and model choice, prefilter tuning). Prefilter recall measured on the dev set **plus a random non-keyword stratum of ~100**. **Sealed test set ~200**, labelled before tuning, scored once at the end. `upstream_named` positives oversampled from keyword hits; metrics reweighted to the population. Agreement: a volunteer double-labels 60, or a blind self-relabel (`round = 2`) after ≥2 weeks, reported as intra-rater agreement.
- **Runtime:** llama.cpp or Ollama, 7B–8B instruction model in 4-bit, JSON-schema output, `unknown` allowed **[fit, speed, licence to verify]**. Results cached by `(content_hash, model_revision, prompt_version)`.

### 8.2 Dependency analysis

- **Events:** event-cluster starts (first-post time), impact ≥ minor.
- **Statistic (per pair U→D):** `n_hits` = number of U events with at least one D start within ±W (binary per U event, which removes D's within-burst clustering). Direction from the pre-declared roles; lag distribution reported.
- **Null:** enumerate **every whole-week circular shift of D at least 4 weeks from zero** (~400 shifts over 8 years). Each shift gives a hit count; the hit probability `p_null` is estimated from them. p-value = binomial upper tail of `n_hits` given `n_u` and `p_null`. If the shift counts are overdispersed relative to binomial (dispersion test), use a beta-binomial fitted to the shift distribution instead.
- **Shocks:** 1-hour bins where ≥5 distinct upstreams outside the pair are in incident are excluded and reported separately.
- **Testing:** pairs filtered before testing only on `n_u ≥ 5` and `n_d ≥ 5`. **One Benjamini–Hochberg run at 5%** on the all-years map at the frozen W, with m stated. "≥3 hits" is a display rule after BH.
- **Window choice (threshold-free):** for W ∈ {15, 30, 60}, rank all tested pairs by p-value on 2017–2023 and compute the AUC of provider-stated pairs; choose the highest; freeze.
- **Validation:** edges fitted on ≤2023 compared with provider-stated pairs from 2024–2026: "agreement with provider-stated dependencies (a lower bound on precision)"; 20 edges hand-checked against public documentation; share of providers that ever name an upstream.
- **Published map:** refitted on all years at frozen W (the headline). Per-period maps (≤2023, 2024+) are **descriptive**, each with its own BH and m stated.
- **Calibration:** shift the **real** U series against the **real** D series by random whole weeks (destroying dependency, keeping structure) and check ~5% false discoveries at the real m; report the smallest planted effect recovered.
- **Limitation:** upstream-to-upstream chains can make one upstream stand in for another.
- Compute: vectorised numpy on the laptop.

### 8.3 Duration model

- **Target:** `resolved_at − first_update.created_at`; open >14 days censored at 14 days; open incidents right-censored.
- **Features (first update only + `history_as_of`):** first-update text embedding (**bge-small-en-v1.5**, pinned, the one embedding model used everywhere), listed components, provider's past durations, hour, weekday, number of open upstream incidents.
- **Models (all always trained, evaluated, reported):** (1) provider median; (2) XGBoost `survival:aft` on tabular features; (3) **PyTorch component 2 (never cut):** discrete-time hazard network, 30 log-spaced bins from 5 minutes to 14 days, over embedding + tabular. Quantiles by inverting the CDF.
- **Serving:** the Worker serves model (2), tabular only, exported as a tree-evaluation JSON (no runtime library; microseconds per incident). The text-aware model (3) scores open incidents at each `sync` and its predictions are published with the release. The site shows both, labelled.
- **Split:** train ≤2023, validate 2024, test 2025–2026; plus a prospective test on live-collected incidents.
- **Metrics:** concordance; median absolute error of log minutes on uncensored rows; 80%-interval coverage by Kaplan–Meier within predicted-quantile bins; censoring rate.

---

## 9. RAG assistant

- **Full assistant (local; demo video; `make assistant`):** full history in the VM; hybrid retrieval (Postgres full-text + pgvector over update chunks, reciprocal rank fusion); date filters in the UI; a local LLM answers only from retrieved items, cites every claim, abstains when evidence is missing; answers cached in Redis (section 11.1).
- **Live site (default):** "Is it upstream now?" from snapshot logic (open upstream incidents × frozen edges); 20 curated questions with precomputed cited answers; keyword search over a static index of the last 6 months (titles + first/last updates), published daily, loaded only on the assistant page.
- **Stretch:** in-browser bge-small query embedding (transformers.js, same revision); opt-in in-browser LLM; hosted LLM only if G7 passes, behind a global daily cap.
- **Scope:** the live assistant states it covers 6 months; older questions are in the unanswerable set.
- **Security:** source text untrusted; no side-effect tools; escaped output with link allowlist; 10 injection tests; titles + first 300 characters only, after a regex/NER pass for personal names; curated answers reviewed by hand.
- **Evaluation (local):** 100 questions (60 historical, 20 "is it upstream?", 20 unanswerable): recall@5, citation validity, abstention accuracy, faithfulness on 50. The eval set and its gold IDs are published; full text needed to rerun it is builder-only, so RAG numbers are reproducible by the builder and **inspectable** by others (stated in done item 2's scope).

---

## 10. Pre-registration

`docs/preregistration.md` (thresholds, window rule, splits, metrics) is committed before analysis; its hash is cited on the results page.

---

## 11. Backend system design essentials

### 11.1 Caching (every layer has an invalidation rule)

| Layer | What | Invalidation |
|---|---|---|
| Status pages | ETag + last content hash per host, in Workers KV | Server decides (304) |
| Edge API | Worker responses cached at Cloudflare's edge: `Cache-Control: s-maxage=60, stale-while-revalidate=300` | Short lifetime; snapshot versions are immutable keys, `latest` pointer switches atomically |
| Static site | Content-hashed JS, CSS, 3D models, textures, fonts: `immutable, max-age=31536000` | New content → new filename |
| Database | Materialised views for per-service stats and edge summaries (VM and Neon) | Refreshed in `sync`, `CONCURRENTLY` |
| LLM extraction | Keyed by `(content_hash, model_revision, prompt_version)` | New model or prompt = new key |
| Embeddings | Keyed by `(content_hash, model_revision)` | Same |
| Assistant answers (local) | **Redis** cache-aside: key = hash(normalised question, filters, `release_id`), TTL 7 days, LRU eviction | New release → new key; stale answers never served |
| Hot retrieval (local) | Redis cache of top-k results per query hash | Same key rule |

### 11.2 Reliability

- **Timeouts** on every outbound call (5 s connect + read in the Worker).
- **Retries** with exponential backoff and full jitter, max 2 per run (the next run retries anyway).
- **Circuit breaker per host** (state in KV): 3 consecutive failures → skip for 2 hours → half-open single probe.
- **Rate limiting:** token buckets per host and global (3.5).
- **Idempotency:** natural-key upserts everywhere; re-running any job is safe.
- **Atomic publish:** new snapshot keys written first, `latest` pointer switched last; `release` row written last.
- **Graceful degradation:** stale banner; Neon write failures don't stop serving; laptop-off mode (section 5).
- **Concurrency:** disjoint Worker shards; Actions workflows use a `concurrency` group; job leases in the queue.

### 11.3 Job queue (VM)

Postgres-backed queue (`job` table) for extraction, embedding and scoring: workers claim with `FOR UPDATE SKIP LOCKED`, take a 10-minute lease, heartbeat, retry up to 3 times with backoff, then park in `failed` for inspection. Lets 60 GPU-hours of extraction **resume after sleep, crash or reboot** and run in parallel with other work.

### 11.4 Data contracts and API

- Public snapshot API (`/v1/open-incidents`, `/v1/upstream-now`, `/v1/freshness`) with a `schemaVersion` field; additive changes only within a version; documented with JSON Schema.
- Golden-file contract between TypeScript and Python normalisers (section 7).
- What we deliberately do not use, and why (ADR): Kubernetes, Kafka, microservices, a separate Redis for the live site (static snapshots make them unnecessary at this load).

### 11.5 Observability

- Structured JSON logs (Worker and Python) with run and shard IDs.
- Metrics stored in `ingest_run` and job tables: run duration, CPU ms, hosts ok/failed/skipped, cache hit rate (304 share), rows written, queue depth, job failures.
- **SLO:** p95 freshness ≤ 60 minutes over 30 days. The daily Actions job computes it and opens a GitHub issue on breach.
- Status panel on the site: freshness, last release, collector health.

### 11.6 Security

Least-privilege database roles (`collector`, `analysis`, read-only); TLS to Neon (`sslmode=require`); secrets only in Cloudflare/Vercel/GitHub secret stores and a git-ignored `.env`; gitleaks in CI; PR workflows use `pull_request` with no secrets; a fine-grained GitHub token scoped to one repository for the keep-alive; dependency updates via Dependabot.

### 11.7 Recovery targets

- VM (full history): **RPO 24 h** (nightly `pg_dump`, 14 kept, `age`-encrypted copy in a private GitHub repo); **RTO ≈ 1 h**, proved by a scripted restore test before launch.
- Neon (live window): rebuildable from the VM plus a re-poll; RPO ≈ the time since the last VM pull.
- Worker state (KV): rebuildable from scratch (first run re-fetches everything).

### 11.8 Capacity plan (checked monthly against free limits)

| Resource | Expected | Free limit |
|---|---|---|
| Worker invocations | 480 cron/day + API requests | 100k requests/day |
| Worker CPU per run | p95 measured in G10 | 10 ms |
| Neon compute | ≈44 CU-h/month | 100 |
| Neon storage | ≈205 MB | 1 GB |
| Vercel | static pages + assets | 1M invocations, 100 GB transfer/month |
| KV writes | at most one per changed shard-state per run, none when nothing changed; measured in G10 and 2.5 against the limit of 1,000/day (verified 2026-12-01) | 1,000/day |
| Actions | CI + daily job (public repo) | Free |

### 11.9 Keep-alive

The Worker calls GitHub's API daily (`PUT .../actions/workflows/{id}/enable`) with the fine-grained token, so the daily publication workflow is re-enabled even after 60 quiet days. If that ever fails, only the daily dataset publication pauses; the live site keeps working.

### 11.10 Design decision records

`docs/adr/`: Worker vs Actions for collection (terms); static snapshots vs API reads from Neon (compute budget); WSL2 vs VirtualBox; natural keys over serial IDs; Postgres queue over a broker; Redis only for the local assistant; binomial week-shift null.

---

## 12. VM and infrastructure

- **VM:** default WSL2 Ubuntu, provisioned by one idempotent script/cloud-init: Postgres 16 + pgvector, Redis, CUDA in WSL, port 5432 and 6379 bound to localhost. If G9 passes, the same provisioning builds a VirtualBox + Vagrant VM to show classic VM creation. Stretch: QEMU boot of the same cloud-init in CI for the restore test **[KVM on runners to verify]**.
- **Scheduling:** Windows Task Scheduler runs `wsl.exe -d Ubuntu -- /opt/fl/nightly.sh` nightly and at logon; the script skips if the last successful run is <20 h old and records each run.
- **Infrastructure as code:** provisioning script (VM); Terraform for the GitHub repository settings and secrets, the Vercel project, and the Cloudflare Worker, cron and KV namespace (official providers). Neon set up by hand and documented. State local, git-ignored, `age`-encrypted backup.

---

## 13. Frontend

### 13.1 Stack and process

Next.js (App Router, TypeScript), React Three Fiber + drei, GSAP ScrollTrigger + Lenis, an open-source WebGL fluid simulation at a 128–256 grid **[licence to check; else write a small shader]**. Palette, type and layout fixed in week 2 with the scroll test page. Frontend is a parallel track from week 2: a bare end-to-end page deployed in week 2, growing weekly on real snapshots.

### 13.2 Scroll and motion

Test page in week 2 with patterns A–D; the builder picks; glass + fluid prototyped on the integrated GPU.

- **A. Pinned glass core** (opening): open-incident count drives fluid turbulence; colour temperature shows the share of upstreams in incident.
- **B. Cascade replay (never cut), a React Three Fiber scene:** services as glass nodes in 3D space joined by dependency threads; scroll scrubs a **provider-stated cascade** minute by minute; nodes crack and threads glow as the failure spreads; statistical edges are an extra layer.
- **C. Depth layers** (cut first). **D. Text and number reveals** for results.

Rules: one scroll driver (`lenis.on('scroll', ScrollTrigger.update)`, `gsap.ticker` drives `lenis.raf`); nothing else listens to wheel events; no forced snapping; no camera flight; every visual encodes data; geometry in code; CC0 HDRI (Poly Haven); NASA textures; glass refracts the fluid texture instead of a second scene pass.

### 13.3 Performance

Tested on the integrated GPU, the NVIDIA GPU and Lighthouse mobile throttling. LCP < 2.5 s; text before 3D; 3D lazy-loaded; initial JS < 350 KB gzipped (excluding the 3D chunk); 3D assets < 3 MB; ≥55 fps desktop; quality by measured frame time (drei `PerformanceMonitor` + `AdaptiveDpr`). **Desktop always renders real-time 3D** (lowest tier reduces resolution and effects); phones get an image sequence (≤2 MB, ~60 WebP frames) with the same story.

### 13.4 Accessibility

Reduced motion disables smooth scroll and scroll-driven animation; keyboard navigation and visible focus; WCAG 2.2 AA; every chart has a table; the map has a text list; results never hidden behind animation.

### 13.5 Pages (cut order: first listed is cut first)

Service pages → live map (falls back to a table) → assistant → home scroll story (never cut, pattern B + D) → methods and limitations (never cut).

---

## 14. Pre-registered metrics

1. Extraction: F1 on the sealed test set for LLM, PyTorch classifier, regex.
2. Edges: m, edges at FDR 5%, agreement with stated pairs (2024–2026), 20 hand checks, per-period descriptive counts.
3. Duration: concordance, log-minute MAE, interval coverage for all three models; backtest and prospective.
4. RAG (local): recall@5, citation validity, abstention accuracy, faithfulness.
5. Backend: p95 freshness; completed runs ÷ expected; host success rate; 304 cache-hit rate; Worker CPU p95; queue throughput.
6. Web: LCP, fps on both GPUs, Lighthouse accessibility.

---

## 15. Testing and reproducibility

- Adapter fixtures (incl. malformed); TypeScript/Python normaliser golden files.
- Idempotency (run twice → no new rows); `change_seq` edit-pull test (edit a row → VM sees it).
- **Leakage:** random `as_of` → every feature row has `available_at <= as_of`; feature code may not read the scored incident's `impact`, `title`, `resolved_at` or extracted start; history only via `history_as_of`; a planted future resolution must not change any feature.
- Null-model calibration on real shifted series (8.2).
- Queue: a killed worker's job is reclaimed after lease expiry.
- Cache: a new `release_id` never returns an old cached answer.
- Cross-runtime embedding equality (cosine ≈ 1).
- Frontend: Playwright smoke, reduced-motion, Lighthouse CI.
- mypy on core packages, TypeScript strict, ruff, eslint in CI.
- Python 3.12 via uv; torch pinned from the `cu128` index; models pinned by revision hash; seeds fixed.
- **Published derived snapshot** (release asset, daily): natural keys, timestamps, hashes, labels, extraction outputs, features, edges, eval set IDs; no full text; with its hash.

---

## 16. Legal, ethics, wording

robots.txt and terms respected; excerpts ≤300 characters with links; "disclosed incidents" and "statistically associated", never "caused by" unless the provider says so (linked); no logos; no rankings; personal-name filter; research notice; non-commercial. GitHub Actions used only for CI and publishing the project's dataset.

---

## 17. Repository layout

```
fault-lines/
  worker/      Cloudflare Worker: live collector, snapshot builder, edge API (TypeScript)
  collector/   Python adapters + backfill, shared normaliser fixtures
  analysis/    clustering, dependency stats, duration models, extraction, distillation, evaluation
  rag/         chunking, embeddings, retrieval, generation, eval sets
  web/         Next.js app, 3D scenes, scroll story
  infra/       WSL/VM provisioning, Vagrantfile, Terraform, backups, sync, migrations
  data/        service list, aliases (committed); everything else git-ignored
  docs/        week1-gate, preregistration, labelling guide, adr/, methods, results
```

---

## 18. Hours and schedule

### 18.1 Core estimates

| Work | Hours |
|---|---|
| Week-1 gate (pilot backfill, service list, terms, G1–G10) | 32 |
| Worker collector, schema, migrations, snapshots, edge API, Neon seed | 32 |
| Full backfill incl. GCP + AWS adapters | 20 |
| Labelling guide, 300 labels, stratum, agreement | 24 |
| LLM extraction, job queue, PyTorch distillation, evaluation | 28 |
| Dependency analysis, validation, hand checks | 30 |
| Duration models (3), evaluation, tree export to Worker | 30 |
| RAG local + Redis cache + live default + eval + security | 30 |
| VM/WSL2 provisioning, sync, scheduler, backups, restore test, Terraform | 18 |
| Backend essentials (breakers, observability, SLO job, capacity plan, ADRs) | 10 |
| Frontend (design system, test page, home story, map, assistant, methods, tiers) | 60 |
| Integration, performance, accessibility, CI hardening | 14 |
| Write-up, video, feedback | 14 |
| **Core total** | **342** |

### 18.2 Phases with budgets and a cut trigger

| Phase | Budget (h) | Contents |
|---|---|---|
| 1 Gate | 32 | Section 4 |
| 2 Foundation | 70 | Worker + schema + backfill + VM/sync + bare site + scroll test page (frontend 10) |
| 3 Labels & extraction | 62 | Labels, LLM, queue, distillation (frontend 10 in parallel) |
| 4 Analysis | 70 | Edges, duration models (frontend 10) |
| 5 RAG & backend essentials | 50 | RAG, caches, observability, SLO (frontend 10) |
| 6 Frontend build-out | 30 | Remaining frontend on real data |
| 7 Hardening & write-up | 28 | Integration, performance, accessibility, write-up, feedback |

**Cut trigger:** if a phase runs ≥25% over its budget, apply the next cut(s) from 19.2 before starting the next phase, sized to recover the overrun.

---

## 19. Risks, fallbacks, cuts

### 19.1 Risks

| Risk | Mitigation | Fallback |
|---|---|---|
| Too few cascades (G3) | Minor incidents; symmetric window; stated pairs | **Fallback product:** disclosed-incident analytics + duration + extraction + RAG; home story still replays a provider-stated cascade; map shows passing edges or says none passed |
| Cloud history thin | 1-year rule for upstreams | Map without that cloud, stated |
| Worker CPU over 10 ms | ETags, small shards (G10) | Laptop collector, freshness only while on |
| Cloudflare outage hits our collector | Status pages keep history | Gap healed on next run; stated |
| Extraction slow | LLM only on distillation set | Smaller set |
| Blackwell GPU support | cu128 pin | CPU/smaller models |
| Neon limits | Write-only, ~44 CU-h | Writes fail softly; VM heals |
| Actions schedule disabled | Worker re-enables daily | Daily publication pauses only |
| VirtualBox slow | WSL2 default | WSL2 only |
| 3D slow on the integrated GPU/phones | Frame-time tiers, fake refraction, phone images | Lower tier |
| Provider objects | Terms, attribution, no rankings | Remove service |
| Schedule slips | Phase budgets + cut trigger | 19.2 |

### 19.2 Core cuts (by hours saved, first cut first; ≈51 h available)

Pattern C (4) → service pages (6) → fluid sim, replaced by static data colour (8) → pattern A (8) → service list to ~80 (6) → live map to a table (6) → RAG eval to 60 questions (4) → Terraform for Cloudflare/Vercel, keep GitHub (4) → Redis replaced by a Postgres cache table (3) → backend metrics dashboard reduced to the status panel (2).

**Never cut:** week-1 gate; leakage tests; pre-registration and honest results; reduced-motion; both PyTorch components; local LLM; RAG; Postgres/SQL; a VM; caching layers 11.1 rows 1–6; job queue; pattern B in 3D; GCP + AWS adapters; methods page.

### 19.3 Stretch (only if ahead)

VirtualBox/QEMU VM extras; in-browser embeddings and LLM; hosted LLM; extra platform adapters; fluid polish.

---

## 20. Items to verify (each with a rule)

| Item | When | If false |
|---|---|---|
| Statuspage feed embeds updates | Week 1 | Detail fetch for changed incidents (planned) |
| Statuspage backfill flag | Week 1 | Timestamp-only exclusion (3.4) |
| GCP / AWS source, format, depth | Week 1 (G1) | Map without them, stated |
| Cloudflare Workers Free needs no card | Week 1 (G6) | Laptop collector |
| Worker CPU per shard | Week 1 (G10) | Smaller shards, then laptop |
| KV free write limit vs ~500/day | Week 1 | Fewer KV writes (host state batched into one key per shard) |
| Neon compute unit, pinning | Week 1 | Re-estimate; writes already minimal |
| Local LLM fit, speed, licence | Weeks 1–2 | Smaller model |
| Fluid sim licence | Week 2 | Own small shader |
| Vercel Hobby allows a personal project | Week 1 | Cloudflare Pages or GitHub Pages for the static site |
| KVM on Actions runners | Stretch | Restore test on the laptop only |
| Hosted LLM terms (G7) | Stretch | Live default only |

---

## 21. Open questions for the builder (before day 1)

1. Weekly hours and any deadline (sets the calendar).
2. (answered; not recorded here)
3. Public GitHub repository OK? (required for free Actions)
4. WSL2 as the default VM, with VirtualBox only if it runs well?
5. Crawler user agent: project name + repo URL only?
6. ~~Redis for the local assistant's cache~~ **Decided 2026-12-01: keep Redis and all backend essentials in section 11.**

---

## 22. Review findings → fixes

**REVIEW.md (v1):** C1 → 3.4, 6.1, 8.3, 15 · C2 → 8.1 · C3 → 5, 11.8 · C4 → 5, 6.1 · C5 → 18 · C6 → 1, 8, 19.2 · C7 → 8.2 · M1 → 3.1, 8.1, 9, 19 · M2 → 6.2 · M3 → 8.2 · M4 → 3.2, 8.2 · M5 → 4 · M6 → 8.1 · M7 → 8.3 · M8 → 5, 8.3, 9 · M9 → 1, 2, 11.5, 11.9 · M10 → 9 · M11 → 12, 5 · M12 → 3.1, 4 · M13 → 1, 9, 15 · M14 → 13.2, 13.3 · M15 → 13.2 · M16 → 3.4, 16 · M17 → 6.1 · M18 → 4, 15 · Minor 1–16 → 6.1, 3.5, 11.6, 11.7, 9, 20, 10, 3.4, 8.2, 13.1, 5, 21.

**REVIEW-v2.md:** N1 → 3.4, 15 · N2 → 2, 18 · N3 → 19.2, 19.3 · N4 → 8.1 · N5 → 8.2 · N6 → 13.2, 13.3 · N7 → 8.2 · N8 → 5 · N9 → 6.1, 15 · N10 → 8.1 · N11 → 8.3, 9 · N12 → 2, 11.9, 16 · N13 → 6.1 · m1 → 3.4 · m2 → 8.3 · m3 → 8.3 (tree JSON, no ONNX for XGBoost) · m4 → 5 · m5 → 5, 6.1 · m6 → 12 · m7 → 5 (no deploy-hook fallback needed) · m8 → 3.4 · m9 → 8.2 · m10 → 5, 11.2 (Actions no longer caches collector state) · m11 → 13.3 · m12 → 3.1, 4 · m13 → 2 (1 GB verified on the current pricing page).
