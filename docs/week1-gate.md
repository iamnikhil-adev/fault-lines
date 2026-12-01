# Week-1 gate (thresholds: PLAN 4 and `preregistration.md`)

Filled in as checks run. A check without a number has not been run.

## G1 Coverage: not yet decided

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

Pending: `python -m collector.probe_history`.

## G8 Prior work: pass with a caveat

Eight sources in `prior-work.md`. No public, statistically validated dependency map built from
status pages was found; StatusGator offers undocumented "relationships" in its product.
