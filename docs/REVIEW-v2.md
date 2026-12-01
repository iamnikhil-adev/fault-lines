# Fault Lines: review of PLAN.md (v2)

Saved from the read-only reviewer's report (it could not write files). Checked against REVIEW.md v1 findings.

**Totals:** 11 FIXED, 14 PARTLY, 0 NOT FIXED. New issues: 1 Critical, 12 Major, 13 Minor.

## 1. Verdicts on v1 findings

| ID | Verdict | Why |
|---|---|---|
| C1 | PARTLY | Leakage test bans `incident.resolved_at`, but features need other incidents' resolution times (N1) |
| C2 | PARTLY | First + resolving update floor exceeds the budget; LLM and distilled model both run on everything (N4) |
| C3 | PARTLY | Nearly every run changes something; snapshot building reads Neon; no usage mechanism (N8) |
| C4 | PARTLY | `change_seq` set only on insert, so edits are invisible to the pull (N9) |
| C5 | PARTLY | Hours total 320, not 300; no phase budgets or cut triggers (N2) |
| C6 | FIXED | Both PyTorch components never cut; 3D wording tracked in N6 |
| C7 | PARTLY | Only 16 distinct shifts; Poisson ignores overdispersion; Besag–Clifford cannot reach BH-level p (N5) |
| M1 | PARTLY | Cut order has no hours; most cuts are already stretch (N3) |
| M2 | FIXED | 12-month Neon subset, ~205 MB with formula |
| M3 | FIXED | Week shifts, symmetric window, shocks, periods, limitation |
| M4 | PARTLY | Choosing W by recall at a threshold contradicts "BH once"; per-period map adds tests (N7) |
| M5 | FIXED | Week-1 restructure |
| M6 | PARTLY | Prefilter recall measured on the sealed test set (N10) |
| M7 | FIXED | Target, censoring, metrics, named models (bin range m2) |
| M8 | PARTLY | MiniLM live vs bge-small in training; live history features from 12 months only (N11) |
| M9 | PARTLY | Keep-alive has no owner; Actions terms check dropped (N12) |
| M10 | FIXED | Precomputed answers default |
| M11 | PARTLY | No scheduler for nightly jobs; WSL2 idles out (m6); release completion marker (m5) |
| M12 | FIXED | Cloud adapters never cut, 1-year rule |
| M13 | PARTLY | Snapshot has no text, so RAG numbers cannot be reproduced from it |
| M14 | FIXED | Fluid grid, fake refraction, frame-time tiers |
| M15 | FIXED | Provider-stated cascade replay |
| M16 | FIXED | Disclosed incidents (normalisation undefined, m8) |
| M17 | PARTLY | Label key blocks self-relabel (N13) |
| M18 | FIXED | cu128 pinned |

## 2. New issues

**Critical**
- **N1** Leakage test forbids data the duration features need. Fix: ban `resolved_at`/`impact` only for the scored incident; other incidents through one helper filtering `resolved_at <= as_of`; planted-future test.

**Major**
- **N2** Hours sum to 320; no phase budgets. Fix: correct totals; per-phase budget with a 25% overrun cut trigger.
- **N3** Cut order frees almost no core hours. Fix: hours per cut, core-only cut list, separate stretch list.
- **N4** Extraction floor exceeds 60 GPU-h. Fix: LLM only on 5k–10k distillation updates + dev/test; distilled PyTorch classifier on everything; state corpus period.
- **N5** Null model mis-sized. Fix: enumerate all whole-week shifts ≥4 weeks (~400); binary per U event; binomial or negative-binomial tail fitted to the shift distribution; calibrate by shifting real series; drop Besag–Clifford.
- **N6** "3D scroll scene" may not be 3D. Fix: pattern B is an R3F scene; image fallback only on phones.
- **N7** Window choice vs "BH once"; per-period tests. Fix: choose W by threshold-free ranking (AUC of stated pairs) on 2017–2023; BH once on the all-years map; per-period edges descriptive with own BH.
- **N8** Neon plan contradicts itself. Fix: budget 2 wakes/hour; snapshots from feed + previous snapshot + release aggregates (Neon write-only on live path); on write failure log and continue.
- **N9** `change_seq` misses edits. Fix: set `change_seq = nextval(...)` in `ON CONFLICT DO UPDATE` or a trigger; edit-pull test.
- **N10** Prefilter recall circular. Fix: measure on dev + random non-keyword stratum; test scored once; test items excluded from distillation data.
- **N11** Train/serve skew. Fix: one embedding model everywhere; publish per-provider history aggregates in the release.
- **N12** Actions terms dropped; keep-alive unowned. Fix: terms row with rule; automated re-enable via API.
- **N13** Label key blocks relabel. Fix: key on `(update_uid, labeller, round)`.

**Minor**
- m1 timestamp exclusion fallback removes long incidents → exclude only first update after or within 5 min of `resolved_at`.
- m2 hazard bins to 7 days vs 14-day censoring → align.
- m3 ONNX export of XGBoost AFT unlikely → run xgboost natively.
- m4 Neon prune has no owner → collector deletes >13 months daily.
- m5 `release` lacks completion marker → insert release row last.
- m6 WSL2 scheduling → Windows Task Scheduler runs `wsl.exe ... nightly.sh`, skip if last run <20 h.
- m7 daily deploy-hook fallback breaks freshness → function proxy with `s-maxage=300`.
- m8 normalisation undefined → each service vs its own trailing 12-month baseline.
- m9 shock rule underspecified → 1-hour bins, distinct upstreams outside the pair.
- m10 Actions cache immutable → per-run key with restore prefix; concurrency group.
- m11 phone frames unbudgeted → cap 2 MB.
- m12 AWS source unnamed → name it in G1.
- m13 Neon storage cap recollection 0.5 GB → re-check (plan's 1 GB was verified on the current pricing page on 2026-12-01).
