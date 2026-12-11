# Where each headline number comes from

Every figure on the Results page and in the README, with the command that produced it and the
file it was read from. All commands run in WSL from the repository root against the local
database (`DATABASE_URL`). Figures marked *builder only* need data that is not published: hand
labels, the sealed test ids or the local model.

| Figure | Value (2026-12-03) | Command | Script | Output |
|---|---|---|---|---|
| G4 extraction recall, sealed test (v5, scored once) | 84 of 109 = 77.1%, precision 95.5% | `make g4` with split `test` (*builder only*) | `analysis/g4.py` | `docs/results/g4-test-v5.json` |
| G4 extraction recall, dev (v5) | 47 of 52 = 90.4% | `make g4` | `analysis/g4.py` | `docs/results/g4.json` |
| G4 recall on tune, by prompt version | v3 77.3%, v4 92.0%, v5 92.0% | `python -m analysis.g4 score tune` | `analysis/g4.py` | `docs/results/g4-tune-v*.json` |
| Distillation set | 10,000 updates | `make distill` | `analysis/distill.py` | `docs/results/distill.json` |
| Distilled classifier, dev | named recall 92.3%, precision 78.7% | `make classifier` (*builder only*: GPU) | `analysis/run_classifier.py` | `docs/results/classifier.json` |
| Duration models, test C-index | hazard net 0.647, XGBoost AFT 0.635, provider median 0.610 | `make models` | `analysis/run_models.py` | `docs/results-draft.md` ("Duration models") |
| Co-failure window | W = 60 min (AUC 0.644; 15 min 0.631, 30 min 0.625) | `make window` | `analysis/run_deps.py` | `docs/results/window.json` |
| Dependency map (12-08, 270 services) | 65 edges of 6,188 pairs; calibration 0 rejected; 2024-2026: 44 of 65 also p < 0.05, stated-pair AUC 0.632 | `make map` | `analysis/run_map.py` | `docs/results/dependency_map.json` |
| Edge hand check (on the 12-03 map of 42 edges) | 20 edges: 4 documented, 2 non-critical, 6 same owner, 8 none found | by hand | none | `docs/edge-checks.md` |
| Retrieval recall@5 (checked set, H8) | 24 of 68 = 35.3% | `make rag-eval` (*builder only*) | `rag/run_eval.py` | `docs/results/rag-recall.json` |
| Prospective duration test (12-08) | n = 21; 80% interval held 66.7% (28.6% ended before p10); p50 median abs error 2,400 min | `make prospective` | `analysis/prospective.py` | `docs/results/prospective.json` |
| Learning-loop gate baseline | dev named recall 92.3% | `make loop-gate` | `analysis/learning/retrain.py` | `docs/results/gate-history.jsonl` |
| Site performance (mobile) | Lighthouse 100/100/100/100 | Lighthouse in Chrome | none | `docs/results/lighthouse-home.report.html` |

Sealed test, other methods (12-11, `python -m analysis.sealed test`, *builder only*,
`docs/results/sealed-test-methods.json`): classifier 82.6% recall, LLM with fallback 80.7%,
regex 80.7%. The gate was set on the LLM, so G4 stays failed.

`make reproduce` rebuilds the map, window, signal test, duration table and prospective figures
from the research snapshot (`make snapshot-research`), published as release `research-20261211`.
