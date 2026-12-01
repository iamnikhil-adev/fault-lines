# Prior work (G8)

Searched 2026-12-01 by the executing agent: about ten web searches and page reads covering commercial aggregators (StatusGator, IsDown), research papers and GitHub. This was shorter than the 2 hours PLAN 4 describes, and covered English-language public pages only.

## Sources

| Source | What it does | Relation to this project |
|---|---|---|
| [StatusGator: monitor dependencies in the v3 API](https://statusgator.com/blog/monitor-dependencies-now-available-in-the-v3-api/) | Commercial aggregator. Says it "automatically identifies relationships" for many services and exposes them to customers. | **Closest prior work.** The pages read do not say how relationships are derived, and publish no statistics, validation or error rate. |
| [StatusGator: Live Outage Map](https://statusgator.com/blog/introducing-the-live-outage-map/) | Live map of outages with related services via "Relationships". | Live view in a product; method not described on the page read. |
| [IsDown vs StatusGator comparison](https://medium.com/@nunotomas/isdown-vs-statusgator-the-complete-comparison-guide-for-it-managers-9be3a22a0f3b) (vendor-side blog) | Status-page aggregation and alerting; correlation with the customer's own metrics. | No vendor-to-vendor co-outage map described. |
| [Wang et al. 2021, service correlation mining (arXiv 2103.03649)](https://arxiv.org/abs/2103.03649) | Outage triage from correlations among services, on one year of internal Microsoft Azure diagnosis data. | Private data, one provider's internal services. |
| [Yang et al. 2021, AID (arXiv 2109.04893)](https://arxiv.org/abs/2109.04893) | Dependency intensity from traces (spans) in a cloud system and a microservice benchmark. | Needs internal tracing; not public status pages. |
| [Cetin, Talluri, Iosup 2021 (arXiv 2110.12237)](https://arxiv.org/abs/2110.12237) | Compares Down Detector user reports with provider-reported failures for three clouds. | Public data, but characterisation only; no cross-company dependency test. |
| [jtprogru/weekly-incident](https://github.com/jtprogru/weekly-incident) | Archives incidents from about a dozen vendor status pages into weekly digests. | Collection only; its README says cross-vendor correlations do not link incidents. |
| [mrshu/github-statuses](https://github.com/mrshu/github-statuses) | Historical mirror of GitHub's status. | Single service. |

## How this project differs

- A **published** cross-company map built from public status histories, with the statistical test, null model, multiple-testing control and calibration stated before analysis (`preregistration.md`).
- Validation against dependencies that providers state themselves, reported with misses.
- Reproducible from a published derived snapshot.

**G8 verdict:** pass, with a caveat. No public, statistically validated dependency map from status pages was found. StatusGator offers unexplained relationship data inside its product, so this project must not claim to be the first to relate services; the claim is the open, tested method.
