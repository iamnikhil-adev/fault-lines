# 0007. Binomial week-shift null for dependency edges

Status: accepted (PLAN 8.2).

Decision: for each upstream and downstream pair, the downstream's incident starts are counted inside the window after upstream events, and compared with the same counts after shifting the upstream series by whole weeks; the p-value is binomial over the shifts. One Benjamini-Hochberg run controls false discoveries; pairs need at least 5 events on each side. Shock hours (at least 5 upstreams in incident) are excluded as common-cause.

Consequences: preserves weekly seasonality that a plain permutation would destroy; calibration is checked by shifting real series (docs/results). G3 (the first test of this signal) failed on the full load (p = 0.424), so the dependency map is reported as an exploratory map, not a finding.
