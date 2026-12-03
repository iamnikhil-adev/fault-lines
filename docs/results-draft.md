

## Duration models

Split: train <=2023, validate 2024, test 2025 onward (PLAN 8.3).

### valid

| model | n | censored | C-index | median abs log error | 80% coverage by bin |
|---|---|---|---|---|---|
| provider median | 13361 | 1.1% | 0.627 | 0.853 | 0.78, 0.76, 0.79, 0.78, 0.79 |
| XGBoost AFT | 13361 | 1.1% | 0.643 | 0.859 | 0.69, 0.66, 0.59, 0.64, 0.68 |
| hazard net | 13361 | 1.1% | 0.662 | 0.809 | 0.78, 0.78, 0.79, 0.80, 0.77 |

### test

| model | n | censored | C-index | median abs log error | 80% coverage by bin |
|---|---|---|---|---|---|
| provider median | 26877 | 1.3% | 0.610 | 0.897 | 0.78, 0.76, 0.78, 0.77, 0.77 |
| XGBoost AFT | 26877 | 1.3% | 0.635 | 0.902 | 0.70, 0.65, 0.57, 0.59, 0.65 |
| hazard net | 26877 | 1.3% | 0.647 | 0.853 | 0.78, 0.79, 0.78, 0.78, 0.74 |

Highest test C-index: **hazard net**. Every model is reported, including losses.

## G4: the local model against hand labels

Prompt v5 (qwen3:8b, revision 500a1f067a9f). It was chosen after seeing the tune-set results (100 keyword hits; 92.0% recall) with stratum as the false-positive check. The frozen dev set passed without being used to choose it: 47 of 52 positives, 90.4% recall, 88.7% precision. The sealed test set is the single final score: 84 of 109 positives, **77.1% recall**, 95.5% precision, 2 wrong providers, 23 positives answered `none`. The 80% line is not met on test, so G4 is reported as failed. Earlier versions: v1 23.1% (dev), v2 73.1% (dev, tuned on dev) and 77.3% (tune). A shell slip ran prompt v3 on dev once (71.2%); it did not influence the choice. Details: docs/decisions.md, docs/deviations.md.
