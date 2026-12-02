

## Duration models

Split: train <=2023, validate 2024, test 2025 onward (PLAN 8.3).

### valid

| model | n | censored | C-index | median abs log error | 80% coverage by bin |
|---|---|---|---|---|---|
| provider median | 6297 | 0.8% | 0.618 | 0.772 | 0.78, 0.76, 0.81, 0.76, 0.82 |
| XGBoost AFT | 6297 | 0.8% | 0.649 | 0.748 | 0.71, 0.65, 0.67, 0.75, 0.75 |
| hazard net | 6297 | 0.8% | 0.668 | 0.719 | 0.77, 0.76, 0.76, 0.80, 0.78 |

### test

| model | n | censored | C-index | median abs log error | 80% coverage by bin |
|---|---|---|---|---|---|
| provider median | 12694 | 1.0% | 0.613 | 0.795 | 0.80, 0.75, 0.79, 0.78, 0.79 |
| XGBoost AFT | 12694 | 1.0% | 0.642 | 0.783 | 0.75, 0.66, 0.63, 0.72, 0.70 |
| hazard net | 12694 | 1.0% | 0.664 | 0.739 | 0.79, 0.78, 0.77, 0.76, 0.77 |

Highest test C-index: **hazard net**. Every model is reported, including losses.
