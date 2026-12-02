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

## G2 Keyword prefilter: queue built, precision waits for H3

`python -m tools.labeller.g2`, 2026-12-02: 1,881 incidents and 3,484 updates in the pilot data
name another tracked provider in the update text. 30 hits were drawn into
`data/labelling/g2.json`. Precision needs the builder's labels (H3), so no number exists yet.
