# Model cards

## 1. Upstream-naming classifier (component 1, step 3.7)

- **Task:** from one status-page update's text, name the other provider involved, or `unknown`, or `none` (54 classes).
- **Encoder:** BAAI/bge-small-en-v1.5, revision 5c38ec7c405ec4b44b94cc5a9bb96e735b38267a (MIT), mean-pooled, plus a linear head. Fine-tuned 3 epochs, learning rate 3e-5, batch 32, seed 0, on one GPU.
- **Training data:** 10,000 updates (9,000 keyword hits, 1,000 others; seed 20261203), labelled by the local LLM (qwen3:8b, revision 500a1f067a9f, prompt v5) with the gazetteer fallback (`analysis/fallback.py`). No hand-labelled item (dev, stratum, tune, test, G2) is in it. The labels are machine labels, so the classifier inherits the extractor's errors.
- **Weights:** `data/models/clf1.pt` (git-ignored); revision fd26df9c1e01 = first 12 hex of its SHA-256.
- **Corpus run:** all 437,967 updates stored in `extraction` (prompt_version `clf1`).
- **Checks (hand labels, `docs/results/classifier.json`):**

| Set | Items | Named recall | Named precision | Accuracy |
|---|---|---|---|---|
| dev | 100 | 92.3% | 78.7% | 81% |
| tune | 100 | 96.6% | 86.7% | 85% |
| stratum | 100 | 2 of 3 | 25.0% | 79% |

  Prefilter recall (a hand label other than `none` predicted as other than `none`), dev plus stratum: 75.3%. Most misses are `unknown` (an outside party not named), which the classifier calls `none`.
- **Sealed test:** not scored (the test set was frozen after G4 failed). The LLM alone scored 77.1% recall on test; the classifier has no test score.
- **Limits:** English status-page text; providers outside the 54 classes become `unknown`; precision on non-keyword text is low (stratum), so use it where the keyword prefilter already fires.

## 2. Duration models (component 2, step 4.5)

Provider median, XGBoost AFT and a PyTorch hazard net (30 log bins, 5 minutes to 14 days) on first-update features and bge-small embeddings; train through 2023, validate 2024, test 2025 onward. Results in `docs/results-draft.md` (hazard net best by C-index 0.650; the AFT's 80% intervals under-cover). Code: `analysis/hazard.py`, `analysis/models.py`, `analysis/run_models.py`.
