# Progress

`[x]` done (all acceptance checks pass) · `[ ]` not done · `[!]` blocked (see blockers.md)

Times are IST wall-clock. Finish times come from commit timestamps; start times are approximate (reconstructed, not logged live). Steps overlap because downloads and probes run in the background.

## Phase 0. Setup
- [x] 0.1 Project root and repository — start 12-01 23:07, finish 12-01 23:10
- [x] 0.2 Accounts (H1) — start 12-01 23:10, repos, Neon, Cloudflare, Vercel verified 12-02 03:32 (gh repo view, wrangler whoami, vercel whoami, SELECT 1); G6 reported by the builder: no card asked, finish 12-02 03:36
- [x] 0.3 VM provisioning — start 12-01 23:10, script done 12-01 23:18, VM provisioned by the lead session; I re-checked pgvector, redis and GPU; run 2 "changes: 0" is the lead's report, not re-run by me, finish 12-02 01:47
- [x] 0.4 Python and CI scaffold — start 12-01 23:18, local checks 12-01 23:24; CI green on GitHub (all four jobs), finish 12-02 03:32
- [x] 0.5 G5 toolchain test — start 12-01 23:25 (downloads in background), finish 12-02 01:07

## Phase 1. Week-1 gate
- [x] 1.0 Pre-registration (commit b4df4fb705ca943a07c3f4c7302c8b37af2ef070) — start 12-01 23:24, finish 12-01 23:25
- [x] 1.1 Candidate service list — start 12-01 23:30, finish 12-01 23:51
- [x] 1.2 History depth probe (G1) — start 12-01 23:52, finish 12-02 00:06
- [x] 1.3 Cloud sources (G1) — start 12-01 23:52, finish 12-02 00:02
- [x] 1.4 Pilot backfill — 75 hosts fetched and loaded 12-02: 77 services, 54,092 incidents, 0 HTTP 429, 56 failed items on the first pass and 0 after the resumable retry; per-service counts in docs/results/pilot_counts.json
- [x] 1.5 Labelling tool v0 + G2 — tool built 12-02 00:23; H3 done by the builder (30 of 30, none skipped); G2 precision 21/30 = 0.70, about 1,300 estimated naming incidents against a threshold of 50: pass (week1-gate.md)
- [x] 1.6 G3 signal test — code and synthetic tests 12-01 23:55 to 12-02 00:01, G3 runner 12-02 00:23; run on the 77-service pilot load 12-02 05:57: p = 0.676, lift 0.88, 6 hits against about 6.8 expected, **fail**; fallback product applies (see week1-gate.md); full load 12-03 (271 services, 134,837 incidents): p = 0.424, lift 1.06, 22 hits against about 20.7 expected, **fail** again, fallback product stays (week1-gate.md)
- [x] 1.7 G8 prior work — start 12-01 23:25, finish 12-01 23:26
- [x] 1.8 G9 VirtualBox — skipped (no VirtualBox), checked 12-02 00:06
- [!] 1.9 G10 Worker CPU test — measured 12-02: failed as written (p95 22.1 ms against 10 ms over the latest 100 runs, 30 shards); open, awaiting the builder (docs/deviations.md)
- [ ] 1.10 Gate decision — docs/week1-gate.md has a decision table, but G10 is open and G4 and G7 have not run; tick when G10 is decided

## Phase 2. Foundation
- [ ] 2.1 Final service list + aliases — run 12-03 after the full load: 269 services included (25 upstream, 244 downstream); data/services.csv sha256 (as committed, LF line endings) b9cfb3b86a2339f10f80c5b0092b0ab01327d65c4eb6e175b1ab20e12ccad936, data/provider_alias.csv sha256 414c7ee6010cb3722642b10118ea40127705795dac57e87c6de6002172c8c367; the clouds are still left out until the GCP parser exists. Code and tests done 12-02 (analysis/services_final.py, analysis/language.py, `make services`: depth, English, terms, robots rules; all 270 hosts ticked as cleared); runs after the full load, then the two CSVs are committed and the hash recorded here; the two clouds wait for the GCP history parser and a decision on AWS (10 months)
- [x] 2.2 Schema and migrations — start 12-02 00:07, scratch checks pass 12-02 00:09, applied to the VM database and to Neon (shared tables only), finish 12-02 03:29
- [x] 2.3 Python adapters and normaliser — start 12-02 00:10, finish 12-02 00:14
- [ ] 2.4 Full backfill — 272 host folders fetched and loaded 12-03 (`make load`): 271 services and 134,837 incidents in the VM database. Google Cloud history added 12-03 by the new parser of the public incident pages (collector/gcp_html.py, `make gcp-history`; 750 pages fetched at one request a second, 731 parsed, 19 merged or empty skipped): 739 incidents from 2021-12-13 to 2026-10-20 instead of 8. Open: AWS reaches back only about 10 months, and both clouds stay out of the final list until the builder clears their terms (the list still says "not individually reviewed")
- [!] 2.5 Worker collector — deployed 12-02 04:39; every shard runs on schedule (100 of 100 recent runs `success`); freshness endpoint correct; first Neon flush landed 12-02 11:00 UTC; 30 shards a minute. BLOCKED on G10: CPU p95 22.1 ms over the latest 100 runs (median 8.4 ms) against the 10 ms line; the builder has not accepted it (decisions.md correction). Options: (a) laptop fallback, (b) further Worker cuts and a re-measure, (c) a different host Builder chose option (c), a different host: candidates and recommendation in docs/host-options.md (corrected: Modal needs a card; the laptop fallback is recommended).
- [ ] 2.6 Neon seed
- [x] 2.7 `sync` skeleton and scheduling — start 12-02 03:49 (approx), sync and nightly.sh done and tested 12-02 03:49 (two scratch databases; real run Neon to VM pulled 0 rows and wrote a release; 20 h skip works); H5 approved by the builder, task FaultLinesNightly created by the lead session (daily 03:00, Ready); the same command run by hand 12-02 03:53 wrote the log and honoured the 20 h skip; the first scheduled run is 03-12-2026 03:00
- [x] 2.8 Backups and restore — start ~12-02 03:50, finish 12-02 03:51 (restore test passes on the current small database; re-measure RTO after the full backfill)
- [x] 2.9 Bare site — live at https://fault-lines-eight.vercel.app and reading the live API; restyled 12-02 to docs/design-direction.md; Lighthouse mobile 100/100/100/100 (docs/results/lighthouse-home.report.html)
- [ ] 2.10 Scroll test page + design direction — `/lab` built 12-03 (web/app/lab): A pinned shader core, B 3D cascade replay (React Three Fiber, glass tier through drei), C depth layers, D number reveals, all on placeholder data; one scroll driver (Lenis feeding ScrollTrigger, gsap ticker driving Lenis), no wheel listeners elsewhere, a reduced-motion path with sliders instead of scrubbing, a forced-tier selector with an fps and GPU readout, 3D lazy-loaded. Checked in the built-in browser on the Intel Arc integrated GPU: renders, scrub moves the minute and the failed list, no console errors. Lighthouse mobile on the live page 12-03: accessibility 100, best practices 100, performance 65 (LCP 1.1 s, but total blocking time 3.9 s from the 3D start-up; the canvases now mount only near the screen, and phones are to get the image sequence per PLAN 13.3). Still to do: fps on the NVIDIA GPU and the glass tier timing (readout is on the page), H6 decided 12-03: "keep B" (read as the cascade replay); A pinned core, C depth layers and D number reveals are cut from /lab (branch design/palette-sun-switch, not merged)
- [x] 2.11 Terraform — start 12-02 04:15, finish 12-02 04:51: applied (7 created, 0 destroyed), Vercel state re-imported, `terraform plan` clean (exit code 0) after a Worker update
- [x] 2.12 Daily Actions job — workflow built and run by hand 12-02 (release asset data-20261201: snapshot, sha256, slo.json); the SLO number now reads: after the Neon fix the first flush landed 12-02 11:00 UTC and the daily check gave status ok, p95 1.2 minutes (one sample, so the figure firms up over the next days); the per-service stats are in the snapshot

## Phase 3. Labels and extraction
- [x] 3.1 Labelling guide — start ~12-02 00:15, finish 12-02 00:19
- [x] 3.2 Samples — drawn 12-03 on the full load (seed 20261202; 434,232 updates in the frame, 11,516 keyword hits, 30 already labelled in G2 left out): dev 100, stratum 100, test 200; the test ids are committed only as hashes (data/test_ids.sha256), the sets are disjoint; summary in docs/results/samples.json. Labelling itself is H7
- [ ] 3.3 Human labelling round 1 (H7)
- [x] 3.4 Job queue — start ~12-02 00:17, finish 12-02 00:19 (tested on a scratch database)
- [ ] 3.5 Prompt + G4 — G4 scoring code and tests done 12-02 (analysis/g4.py, `make g4`: recall on dev positives against the 80% line, precision, population-reweighted figures); prompt v1 exists; the G4 number needs the labelled dev set (H7) — dev labelled 12-03 (100 items, 4 unclear, 52 positives). G4 v1 (frozen as written): recall 23.1% (12/52), FAIL (docs/results/g4-v1.json). G4 v2 (clouds added to the provider list after reading dev misses, so TUNED ON DEV): recall 73.1% (38/52), precision 84.4%, still below the 80% line (docs/results/g4-v2-tuned-on-dev.json); remaining misses 10 as "none", 2 as "unknown", 2 wrong provider. Fallback per PLAN: second model or regex + labels; 3.6 does not start until the builder chooses
- [ ] 3.6 Distillation set via the queue — code and tests done 12-02 (analysis/distill.py: all hits plus a random stratum of at least 1,000, 5,000 to 10,000 in all, dev, stratum and sealed test sets excluded, GPU-hour budget formula at 145 per minute; `make distill`); it refuses to run until step 3.2 has drawn the sets, and the prompt must be frozen after G4 first
- [ ] 3.7 PyTorch classifier (component 1) — code and tests done 12-03 (analysis/classifier.py: hashing-tokenizer TinyEncoder for tests and smoke runs, HFEncoder for MiniLM, fit/predict/score with named recall, precision and prefilter recall; 3 tests pass on a synthetic task, held-out accuracy above 0.9); the real run needs the distillation labels (3.6) and writes the model card in docs/models.md
- [ ] 3.8 Relabel round 2 (H7)

## Phase 4. Analysis
- [x] 4.1 Event clustering + shock bins — real run 12-03 (`make events`, docs/results/events.json): 106,130 incidents on the final list (25 upstream, 244 downstream) cluster into 104,615 events (0.986 per incident); 15,075 shock hours (at least 5 upstreams in incident), by year 2018: 3, 2020: 12, 2021: 264, 2022: 1,544, 2023: 2,888, 2024: 2,044 and so on; 5 hand-made-sequence tests pass
- [ ] 4.2 Window choice — code and tests done 12-02 (analysis/deps/pairs.py: AUC of provider-stated pairs, narrower window wins ties); needs the extraction's stated pairs and the full data — runner added 12-03 (`make window`, analysis/run_deps.py): reads stated pairs from the extraction table and refuses to run until extractions exist, so no window is chosen on regex guesses
- [ ] 4.3 Dependency map — code and tests done 12-02 (per-pair week-shift test, n_u and n_d at least 5, one Benjamini-Hochberg run, calibration by shifting real series); the real run is held until the full load so no result is seen early
- [ ] 4.4 Duration features + leakage tests — part done 12-02 03:52: history_as_of, first-update-only feature input and leakage tests (random as_of, planted future resolution) pass; embeddings and the feature table need the extraction data
- [x] 4.5 Duration models — full-load run 12-03 (test n 26,855, 2025 onward): C-index hazard net 0.650, XGBoost AFT 0.635, provider median 0.610; median absolute log error 0.845, 0.904, 0.897 (the AFT is slightly worse than the baseline there); 80% interval coverage by bin: hazard net 0.74 to 0.77, provider median 0.76 to 0.78, AFT only 0.57 to 0.70 (under-covers); all three in docs/results-draft.md. Earlier first run 12-02 06:05 on the 77-service pilot load (test n 12,694): C-index hazard net 0.664, XGBoost AFT 0.642, provider median 0.613; the AFT's 80% intervals under-cover (0.63 to 0.75 by bin) and lose to the baseline there; rerun after the full load. Code done 12-02 05:44: provider median, XGBoost AFT (`survival:aft`), hazard net (30 log bins, 5 min to 14 d), metrics and `make models` runner, tests pass on synthetic data; the real run needs the loaded data and the first-update embeddings
- [ ] 4.6 Serving export — part done 12-02 05:44: trees to JSON, Worker evaluator (`worker/src/trees.ts`), parity within 1e-6 on a generated fixture; hazard-net scores at each `sync` still to do (needs a trained model); remaining-time quantiles for an open incident (conditional on how long it has run) done 12-02 in analysis/remaining.py with torch-free bins; the sync step that scores open incidents needs the trained models saved from `make models`
- [ ] 4.7 Materialised views + release publish — part done 12-02: per-service stats against each service's own trailing 12-month baseline (analysis/service_stats.py) are in the daily snapshot; edge summaries, the release asset with models and the Worker pickup check wait for the dependency map and trained models

## Phase 5. RAG and backend essentials
- [x] 5.1 Corpus and indexes — re-run 12-03 on the full load: 439,163 chunks, all embedded on the GPU (sizes in capacity.md). Earlier: start 12-02 05:00, finish 12-02 04:56: re-run 12-02 05:57 on the 77-service pilot load: 174,819 chunks queued, embeddings done on the GPU (earlier run: 21,142 chunks from 44 services); sizes in capacity.md; re-run after the full load
- [ ] 5.2 Retrieval + eval set — hybrid retrieval with RRF and date/service filters built and tested 12-02 05:03; the 100-question eval set and recall@5 need the full data and H8 — the 100-question draft was generated 12-03 (docs/eval/rag-eval-draft.jsonl: 30 title, 30 snippet, 20 upstream, 20 unanswerable; seeded) and waits for the builder to verify each row (H8)
- [ ] 5.3 Generation + Redis cache — cited answers, abstention and the Redis cache (7-day TTL, key includes release id) built and tested 12-02 05:03; real trial on 44 loaded services answered with correct citations, abstained on an off-topic question, cache hit counted; citation validity and abstention rates still to be measured on the eval set
- [ ] 5.4 Security + faithfulness — code done 12-02 05:44: escaped rendering, link allowlist, image removal, name filter, 11 injection/output-safety tests pass; H9 hand-check and the faithfulness number need the eval set
- [ ] 5.5 Live assistant default
- [ ] 5.6 Observability, SLO, capacity, ADRs

## Phase 6. Frontend build-out
- [ ] 6.1 Home story — design direction written and the live pages restyled 12-02 (docs/design-direction.md; Lighthouse mobile 100/100/100/100, live open-incident ledger, checked at 375, 768 and 1280); the replayed cascade story, 3D and scroll scenes wait for /lab and H6
- [ ] 6.2 Live map, assistant, methods, service pages — live map page built and deployed 12-03 (/map: every service by category, worst open severity as shape plus word, live feed; Lighthouse mobile 96/100/100/100, LCP 1.7 s); the assistant page waits for the eval set and the live assistant default
- [ ] 6.3 Performance and tiers
- [ ] 6.4 Accessibility

## Phase 7. Hardening and release
- [ ] 7.1 Sealed test scoring
- [ ] 7.2 Prospective duration test
- [ ] 7.3 Results page and README
- [ ] 7.4 `make reproduce`
- [ ] 7.5 Demo video and write-up
- [ ] 7.6 Feedback (H10)
- [ ] 7.7 Final audit
