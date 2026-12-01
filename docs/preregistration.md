# Pre-registration

Committed before any G2, G3 or model result is computed. This file is never edited afterwards; changes go in `deviations.md` with the reason, and the results page lists them.

Part 1 is copied verbatim from `PLAN.md` v3 (section numbers kept). Part 2 fixes two details the plan leaves open; it was written before any incident data had been fetched.

# Part 1. Copied from PLAN.md

## 4. Week-1 gate (thresholds fixed now)

Week 1 may borrow half a buffer week. A throwaway **pilot backfill** (~30 upstreams + ~50 downstreams) runs on day 1.

| Check | Pass | If it fails |
|---|---|---|
| G1 Coverage | ≥80 Statuspage services with ≥2 years history; GCP + the named AWS source with ≥1 year | <80: stop and rethink; a cloud missing: map without it, stated |
| G2 Labels exist | ≥50 incidents naming an upstream (keyword pass + manual check of 30) | Validation relies on hand-checked edges only |
| G3 Signal | 20 major/critical upstream event clusters sampled with a fixed seed from 2019–2023; test as in 8.2; one-sided p < 0.05; effect size recorded | Fallback product (section 19) |
| G5 Toolchain | torch from the `cu128` index runs a training step on the RTX 5070 inside WSL2; local LLM throughput measured with batched decoding | CPU/smaller models |
| G6 Sign-ups | Neon, Vercel, GitHub, Cloudflare complete with no card requested | Replace that service; never enter a card |
| G8 Prior work | 2-hour search (IsDown, StatusGator, papers, GitHub) finds no public dependency map from status pages | State the difference, or lead with duration + RAG |
| G9 VM | VirtualBox + Vagrant Ubuntu runs Postgres at near-native speed beside WSL2 | WSL2 is the VM (section 12) |
| G10 Live collector | A Worker shard of 25 services fits in 10 ms CPU per run (measured over 50 runs, p95), with ETags | Smaller shards; if still over, collector runs from the laptop (freshness only while the laptop is on, stated) |
| G4 (week 2) | Local LLM recovers the named upstream on ≥80% of dev-set positives | Second model or regex + labels |
| G7 (stretch) | Card-free hosted LLM whose terms allow a public demo | Live default only (section 9) |

Output: `docs/week1-gate.md`.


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


## 9. RAG assistant

- **Full assistant (local; demo video; `make assistant`):** full history in the VM; hybrid retrieval (Postgres full-text + pgvector over update chunks, reciprocal rank fusion); date filters in the UI; a local LLM answers only from retrieved items, cites every claim, abstains when evidence is missing; answers cached in Redis (section 11.1).
- **Live site (default):** "Is it upstream now?" from snapshot logic (open upstream incidents × frozen edges); 20 curated questions with precomputed cited answers; keyword search over a static index of the last 6 months (titles + first/last updates), published daily, loaded only on the assistant page.
- **Stretch:** in-browser bge-small query embedding (transformers.js, same revision); opt-in in-browser LLM; hosted LLM only if G7 passes, behind a global daily cap.
- **Scope:** the live assistant states it covers 6 months; older questions are in the unanswerable set.
- **Security:** source text untrusted; no side-effect tools; escaped output with link allowlist; 10 injection tests; titles + first 300 characters only, after a regex/NER pass for personal names; curated answers reviewed by hand.
- **Evaluation (local):** 100 questions (60 historical, 20 "is it upstream?", 20 unanswerable): recall@5, citation validity, abstention accuracy, faithfulness on 50. The eval set and its gold IDs are published; full text needed to rerun it is builder-only, so RAG numbers are reproducible by the builder and **inspectable** by others (stated in done item 2's scope).


## 10. Pre-registration

`docs/preregistration.md` (thresholds, window rule, splits, metrics) is committed before analysis; its hash is cited on the results page.


## 14. Pre-registered metrics

1. Extraction: F1 on the sealed test set for LLM, PyTorch classifier, regex.
2. Edges: m, edges at FDR 5%, agreement with stated pairs (2024–2026), 20 hand checks, per-period descriptive counts.
3. Duration: concordance, log-minute MAE, interval coverage for all three models; backtest and prospective.
4. RAG (local): recall@5, citation validity, abstention accuracy, faithfulness.
5. Backend: p95 freshness; completed runs ÷ expected; host success rate; 304 cache-hit rate; Worker CPU p95; queue throughput.
6. Web: LCP, fps on both GPUs, Lighthouse accessibility.


# Part 2. Operational details not in PLAN.md (added by the executing agent, 2026-12-01)

## G3 pooled test

PLAN 8.2 defines the test for one pair; G3 samples 20 clusters from many upstreams, so it is pooled as follows.

- Window: the 261 whole weeks `[2018-12-31 00:00, 2024-01-01 00:00)` UTC. Clusters are sampled from those starting in 2019-01-01 to 2023-12-31.
- Sample: 20 clusters with impact major or critical (a cluster's impact is the highest among its members), drawn uniformly without replacement from all such clusters of the pilot upstreams, sorted by (start time, service slug), using Python `random.Random(20261201).sample`. If fewer than 20 exist, all are used and the count is stated.
- Downstreams: every pilot downstream whose history starts on or before 2018-12-31.
- W = 60 minutes (the widest candidate window of 8.2; the window choice in 8.2 comes later and does not change G3).
- Trials: n = number of (sampled cluster, downstream) combinations outside shock bins. A hit: the downstream has at least one event-cluster start (impact at least minor) within ±W of the sampled cluster's start.
- Null: every circular shift of all downstream series together by k whole weeks, k = 4 … 257. `p_null` = mean over shifts of hits / n.
- p-value: binomial upper tail of the observed hits given n and `p_null`. Overdispersion test: sum over shifts of (x − n·p_null)² / (n·p_null·(1 − p_null)) against chi-squared with (number of shifts − 1) degrees of freedom; if its upper-tail p < 0.05, use instead a beta-binomial fitted to the shift counts by the method of moments.
- Effect size: observed hit rate divided by `p_null`, and observed minus expected hits.
- Pass: one-sided p < 0.05.

## Dispersion test elsewhere

The same chi-squared dispersion test and method-of-moments beta-binomial apply to the per-pair tests of 8.2.
