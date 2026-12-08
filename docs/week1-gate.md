# Week-1 gate (thresholds: PLAN 4 and `preregistration.md`)

Filled in as checks run. A check without a number has not been run.

## G1 Coverage: Statuspage part passes; AWS falls back

### Clouds (`python -m collector.probe_cloud`, output `results/cloud_depth.json`, 2026-12-01)

| Source | Earliest | Latest | 1-year rule |
|---|---|---|---|
| Google Cloud `incidents.json` (8 incidents) | 2026-02-27 | 2026-10-20 | short on its own |
| Google Cloud per-product history pages (758 incident links) | 2021-12-07 | not computed | **met** |
| AWS public history feed (30 events) | 2026-01-28 | 2026-11-15 | **not met** (about 10 months observed) |

The AWS figure is the earliest event present. The probe cannot tell a rolling 12-month window
with a quiet start apart from a shorter one. PLAN 4 fallback if it stays short: "a cloud missing:
map without it, stated".

### Statuspage services with at least 2 years of history (needs ≥ 80)

`python -m collector.probe_history`, output `data/history_depth.csv`, 2026-12-01; 0 HTTP 429.

| Statuspage services probed | with ≥ 2 years | upstream | downstream | with ≥ 1 year |
|---|---|---|---|---|
| 286 | **270** | 25 | 245 | 275 |

**Pass** (270 ≥ 80). Depth is the first month holding an incident; terms review and the English
and inclusion rules (step 2.1) have not been applied yet.

**G1 decision:** coverage passes; Google Cloud meets the 1-year rule through its history pages;
AWS does not yet, so the plan's fallback applies to AWS until the builder says otherwise.

## G8 Prior work: pass with a caveat

Eight sources in `prior-work.md`. No public, statistically validated dependency map built from
status pages was found; StatusGator offers undocumented "relationships" in its product.

## G9 VirtualBox: skipped

VirtualBox is not installed (checked 2026-12-02). G9 skipped, WSL2 default.

## G5 Toolchain: pass (2026-12-02)

`scripts/g5_torch.py` → `results/g5_torch.json`; `scripts/g5_llm_bench.py` → `results/g5_llm.json`.

- **torch** 2.11.0+cu128 inside WSL2 trains a 100-step model on device `cuda` (RTX 5070 Laptop, sm_120): loss 0.965 → 0.146.
- **Local LLM:** `qwen3:8b` (Q4_K_M, Ollama 0.40.19, digest in the JSON). Licence: Apache 2.0, which permits this use (the licence text is in the model's metadata).
- **Throughput** on 200 synthetic status updates (short texts, JSON-schema output, 2,048-token context), all 200 outputs valid JSON:

| Parallel requests | Updates per minute | Model on GPU |
|---|---|---|
| 1 | 100.3 | 100% |
| 4 | **144.8** | 100% |
| 8 | 24.5 | 78% (spills to CPU) |

Use 4 parallel requests. At about 145 per minute, 10,000 updates take about 1.2 GPU-hours, far under the 60-hour budget; real updates are longer than the synthetic ones, so re-measure in step 3.6. Extraction accuracy is G4, not measured here.

## G6 Sign-ups: pass (reported by the builder)

GitHub, Neon, Cloudflare and Vercel completed with no card requested. Cloudflare Workers Free needing no card (PLAN 20) is confirmed by the same report.

## G3 Signal: fail on the pilot set (pre-registered test, run once)

`python -m analysis.g3`, output `results/g3.json`, 2026-12-02, seed 20261201, window 60 minutes,
as fixed in `preregistration.md` Part 2. Data: the 77-service pilot load (54,092 incidents).

| Clusters available | Pairs tested (n) | Hits | Null rate | p (one-sided) | Lift | Excess hits | Dispersion | Pass |
|---|---|---|---|---|---|---|---|---|
| 1,262 | 882 | 6 | 0.0077 | **0.676** | 0.88 | -0.8 | not overdispersed | **no** |

Six downstream incident starts followed the sampled upstream clusters inside the window, where
about 6.8 were expected from the shifted-week null. There is no signal in this pooled test.
Nothing was changed after seeing the result: window, seed and threshold are as committed.

**G3 decision (guide step 1.6):** continue with the fallback product (PLAN 19.1): disclosed
incident analytics, duration, extraction and RAG. The home story replays a provider-stated
cascade. The map shows the edges that pass, or says that none passed. The full 286-service load
(step 2.4) will be tested under the same pre-registered rule, and that result is reported
whichever way it falls.

**G3 on the full load (2026-12-03, `make g3-full`, `docs/results/g3-full.json`):** same seed,
window and rule; n = 2,808 pairs, 22 hits against a null rate of 0.0074, p = **0.424**, lift
1.06, overdispersed. **Fail** again; the fallback product stands. (The dependency map's
week-shift test with a Benjamini-Hochberg pass, step 4.4, is a different test and keeps 42 edges.)

### G3 on the full load (run 2026-12-03, same pre-registered rule)

`python -m analysis.g3 --full`, output `results/g3-full.json`, seed 20261201, window 60 minutes, unchanged.
Data: the full load (271 services, 134,837 incidents), 156 downstream services, 20 sampled upstream clusters of 1,262 available (2 excluded as shocks).

| Pairs tested (n) | Hits | Null rate | p (one-sided) | Lift | Excess hits | Dispersion | Pass |
|---|---|---|---|---|---|---|---|
| 2,808 | 22 | 0.0074 | **0.424** | 1.06 | +1.3 | overdispersed | **no** |

22 downstream incident starts followed the sampled upstream clusters inside the window, where about 20.7 were expected from the shifted-week null. The pooled test again shows no signal (G3 fails on the full set too). The fallback product stays in force. Nothing was changed after seeing the result. The per-pair dependency map (step 4.3) is a separate pre-registered test and has not been run.


## G2 Keyword prefilter: pass

`python -m tools.labeller.g2` (queue) and `--report` (precision), 2026-12-02, on the 77-service
pilot load. The keyword pass finds 1,881 incidents (3,484 updates) whose text names another
tracked provider. The builder labelled 30 of them, drawn at random into the queue (30 of 30
labelled, none skipped, none `unclear`; stored as round 0, split `dev` in `label`).

| Label | Items |
|---|---|
| names a tracked provider | 21 (AWS 8, Cloudflare 4, Google Cloud 3, Azure 2, PayPal 2, GitHub 1, Python infra 1) |
| `unknown` (a name the pass matched that the builder could not tie to a provider) | 9 |
| `none` | 0 |

**Precision 21 / 30 = 0.70** (Wilson 95% interval about 0.52 to 0.83). `unknown` counts as not
correct, so 0.70 is the conservative reading. The PLAN 4 line is at least 50 incidents naming an
upstream: 0.70 of 1,881 is about 1,300 with an interval of about 980 to 1,560, far above 50.

**G2 decision:** pass. The keyword pass is a recall tool with moderate precision, so extraction
(step 3.5) and the labelled sets, not the keyword hit, define what counts as naming an upstream.
These 30 labels were made with the keyword hit in view and are not part of the sealed test set.

## G10 Live collector: fail as written; Worker running provisionally, decision open

Cloudflare analytics for the cron (`scratchpad/cpu.py`), 2026-12-02. Plan pass line: p95 of 10 ms
CPU per run with ETags.

| Setup | Runs | Hosts per run | CPU p50 | CPU p95 | CPU max | Subrequests per run (median / max) |
|---|---|---|---|---|---|---|
| 10 shards, every 3 minutes (03:48 to 08:45 UTC) | 98 | about 29 | 20.4 ms | **35.0 ms** | 63.3 ms | 32 / 37 |
| 30 shards, every minute (09:20 to 09:45 UTC, after the reshard settled) | 25 | about 10 | 8.3 ms | **29.8 ms** | 49 ms | 10 / 20 |
| 30 shards, every minute, the 100 most recent runs (10:27 to 12:07 UTC) | 100 | about 10 | 7.9 ms | **20.3 ms** | 43.2 ms | median 10 |

Smaller shards halved the typical run (median 20.4 to 8.3 ms, under the line), but the tail did
not move: the slow runs are the ones that process a changed incident (parsing, hashing, a KV
write) and one such run costs 30 to 50 ms whatever the shard size. **G10 therefore fails as
written** (p95 about 30 ms against 10 ms).

Observed on the platform: all 100 of the most recent runs, and every run since deployment, ended
`success`; none was stopped for CPU, with a peak of 63 ms. So Cloudflare is not enforcing the 10 ms
figure on cron runs on this account, whatever the plan's documentation reading says.

**G10 status: failed as written; the Worker is running provisionally and the plan's fallback (laptop collector) is NOT yet ruled out. The builder's decision is open (docs/deviations.md).** Interim: the Cloudflare Worker keeps running at 30 shards a minute, and the risk is: if the
platform starts enforcing 10 ms, runs that process changes would be cut off. The daily job already
reports freshness, and any non-`success` status will be added to its SLO check. The plan's last
fallback (collector on the builder's laptop, freshness only while it is on) stays available and is
not used. This is a judgement call against the plan's wording; the builder can overrule it.

Builder decision (relayed 2026-12-02 12:25 UTC): keep the Cloudflare Worker on the 30-shard setup. The 100-run measurement above does not reach the 10 ms p95 line (p95 20.3 ms, 37% of runs over 10 ms, p99 28.7 ms; every run ended `success`). The laptop fallback was not taken on this measurement; the gap to the pre-registered line stays open and is reported as such.

**G10 status (2026-12-02, corrected): failed as written and OPEN.** The builder had not accepted the Worker (their words, as relayed: "if it fits good, if not then we will think of something else"). Latest 100 runs (12:34 to 14:13 UTC): p50 8.4 ms, p95 22.1 ms, p99 27.0 ms, 42% of runs over 10 ms, all `success`. The Worker keeps running unchanged while the builder chooses between the laptop fallback, further Worker cuts with a re-measure, or a different host. Recorded in docs/deviations.md.

**G10 re-measured (2026-12-08):** latest 100 cron runs (15:22 to 17:02 UTC), same 30-shard setup: p50 9.0 ms, **p95 21.3 ms**, p99 27.6 ms, 41 of 100 runs over 10 ms, all 100 `success`. Still fails the 10 ms line. Since 12-02 the site reads the Appwrite collector (hourly, no card); the Worker is kept because it is the only writer to Neon, which `make sync`, the daily snapshot and the models read.

Options for the builder (one reply picks one):

| Option | What happens | Cost | G10 outcome |
|---|---|---|---|
| **(a) Appwrite only (recommended)** | The builder adds the Neon collector URL to the Appwrite function as a variable; the collector writes Neon as the Worker does now; once it has fed Neon cleanly for a day, the Worker's cron is retired (builder approves that step) | one console step by the builder; Appwrite then holds a write credential for Neon; Neon updates hourly instead of every 30 minutes | closed by the plan's "different host" fallback, which the builder chose on 12-02; the 10 ms line no longer applies |
| (b) Keep the Worker as a stated deviation | nothing changes | none now; if Cloudflare starts enforcing 10 ms on Free cron runs, the 41% of runs that process a change fail and Neon stops getting new incidents until noticed (the daily SLO check would flag it) | fail, accepted and stated |
| (c) Laptop collector (pre-registered fallback) | the Worker cron is retired and the laptop collects while it is on | no accounts or credentials; Neon is fed only while the laptop is awake (gaps overnight) | closed by the pre-registered fallback |

## G4 Extraction recall: dev pass, sealed test fail (scored once)

Local LLM `qwen3:8b`, prompt v5 (`make g4`, `analysis/g4.py`). Dev: 47 of 52 positives recovered
= **90.4%** (precision 88.7%; `docs/results/g4.json`). Sealed test, scored once (2026-12-03):
84 of 109 = **77.1%** (precision 95.5%; `docs/results/g4-test-v5.json`), under the 80% line. The
dev set flattered the model; the test set is now frozen. **G4 decision:** fail on the
pre-registered test; the project uses the plan's fallback (gazetteer fill-in for the model's
misses), and every figure that depends on extraction says so.

## G7 Hosted LLM (stretch): not run

A card-free hosted LLM whose terms allow a public demo. Not pursued: the live default does not
need it (PLAN 9). Revisit only if a hosted assistant is wanted.

## 1.4 Pilot backfill (counts and 429s)

75 hosts fetched at no more than 1 request per second each, 4 workers per host, robots.txt
respected. HTTP 429 responses: **0**. Failed items on the first pass: 56 (timeouts on a few large
hosts), **0** after the resumable retry. Loaded: 77 services (the 75 hosts plus the two clouds'
placeholders), 54,092 incidents, 237 MB of compressed raw pages (not published). Per-service
counts and date ranges: `docs/results/pilot_counts.json`.

## Week-1 gate decision (step 1.10)

| Gate | Result | Decision |
|---|---|---|
| G1 Coverage | pass (270 Statuspage services with at least 2 years; Google Cloud via history pages; AWS about 10 months) | proceed; AWS left out of the map, stated |
| G2 Keyword prefilter | pass (21 of 30 = 0.70; about 1,300 estimated incidents against 50) | proceed |
| G3 Signal | **fail** on the pilot set (p = 0.676, lift 0.88) and on the full load (p = 0.424, lift 1.06) | continue with the fallback product (PLAN 19.1) |
| G4 Extraction recall | dev 90.4%; **sealed test 77.1%** against 80% (scored once) | fail: the plan's fallback (gazetteer fill-in), stated on every dependent figure |
| G5 Toolchain | pass | proceed |
| G6 Sign-ups | pass, no card requested | proceed |
| G7 Hosted LLM | stretch, not run | skipped |
| G8 Prior work | pass with a caveat | state the difference on the site |
| G9 VM | skipped, WSL2 is the VM | proceed |
| G10 Live collector | **fail** as written (p95 21.3 ms against 10 ms, latest 100 runs on 12-08) | **open**: the site already reads Appwrite; the builder picks (a) Appwrite only, (b) keep the Worker as a deviation, or (c) the laptop (options table under G10) |

No gate says stop (G1 is well above 80). G10 is the only gate without a decision: one reply from the builder closes it, and then this table is complete. G3 failing sends the project down the fallback product,
as the plan prescribes; nothing about the test was changed after seeing it.
