

## Duration models

Split: train <=2023, validate 2024, test 2025 onward (PLAN 8.3).

### valid

| model | n | censored | C-index | median abs log error | 80% coverage by bin |
|---|---|---|---|---|---|
| provider median | 13215 | 1.1% | 0.627 | 0.853 | 0.78, 0.76, 0.79, 0.77, 0.79 |
| XGBoost AFT | 13215 | 1.1% | 0.643 | 0.857 | 0.69, 0.66, 0.60, 0.64, 0.68 |
| hazard net | 13215 | 1.1% | 0.664 | 0.815 | 0.78, 0.77, 0.77, 0.79, 0.77 |

### test

| model | n | censored | C-index | median abs log error | 80% coverage by bin |
|---|---|---|---|---|---|
| provider median | 26855 | 1.3% | 0.610 | 0.897 | 0.78, 0.76, 0.77, 0.77, 0.77 |
| XGBoost AFT | 26855 | 1.3% | 0.635 | 0.904 | 0.70, 0.66, 0.57, 0.58, 0.66 |
| hazard net | 26855 | 1.3% | 0.650 | 0.845 | 0.77, 0.77, 0.75, 0.77, 0.74 |

Highest test C-index: **hazard net**. Every model is reported, including losses.
