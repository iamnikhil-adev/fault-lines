# Fault Lines: review of PLAN.md (v1)

**Target:** `fault-lines/PLAN.md` (whole document, sections 1 to 18)
**Date:** 2026-12-01
**Method:** five reviewers worked in parallel. Their findings were merged and deduplicated. Each finding lists the lenses that raised it. Severity is the highest any reviewer gave, adjusted where reviewers disagreed. All fixes respect the hard constraints: zero spend, no payment card, one builder, the stated laptop, and every showcase item kept.

## Reviewer status

| Reviewer | Status |
| --- | --- |
| `egm-design` | completed |
| `egm-implementation-readiness` | completed |
| `egm-zoom-out` | completed |
| `egm-inventive-catalyst` | completed |
| `egm-comprehension` | completed |

**Totals:** 7 Critical, 18 Major, 16 Minor.

Lens abbreviations: DES = design, IR = implementation readiness, ZO = zoom-out, IC = inventive catalyst, COMP = comprehension.

---

## Critical

### C1. The point-in-time rule erases all backfilled history, and incident-level fields leak the outcome
- **Section:** 6 (point-in-time rule), 3.4, 8.3, 13 (leakage tests)
- **Lenses:** all five
- **Problem:** Features filter on `first_seen_at <= as_of`. Every backfilled row is first seen in week 3 (December 2026), so any `as_of` in 2017 to 2025 returns nothing. The other path is that the builder quietly loosens the filter, and then the leakage test passes without testing anything. A second problem: `history.json` and `incidents/{id}.json` return the *final edited* incident. `impact` (often raised mid-incident and strongly tied to duration), `title`, components and `resolved_at` all reflect the end state. Training would use final-state values while live scoring sees first versions. That is target leakage plus train/serve skew. `stated_start_at` is often taken from later updates, so it is also not "available at the first update".
- **Why it matters:** The duration model either cannot train or its headline concordance is inflated. That puts headline number 3 at risk, along with the plan's "never cut: leakage tests" promise.
- **Fix:**
  - Add one column, `available_at`. For backfilled rows it is the update's own provider `created_at`. For live-collected rows it is `first_seen_at`.
  - Filter features and write the leakage test against `available_at`.
  - Build duration features only from the append-only first `incident_update` (its body, time and listed components). Never use incident-level `impact`, `title`, `resolved_at` or extracted `stated_start_at`.
  - Add a test asserting that feature code never reads those columns.
  - Flag rows as backfilled or live-observed. Report a small prospective test on the live-collected weeks next to the 2025 to 2026 backtest.
  - Drop `incident_version.raw_jsonb` from v1, or keep it only in the VM. Historical edits cannot be recovered after the fact; say so in Methods.

### C2. LLM extraction over the full corpus needs about 830 GPU-hours, but week 4 has about 20
- **Section:** 8.1, 15 (week 4), 4 (G5)
- **Lenses:** DES, IR, IC, COMP
- **Problem:** Section 6 implies about 1.5M updates (250 × 150 × 8 × 5). At the G5 pass rate of 30 updates/min that is about 50,000 minutes, roughly 35 days of nonstop GPU time. Even the 24-month slice (about 375k updates) takes about 210 hours.
- **Why it matters:** Weeks 5 (edge validation) and 6 (duration features) depend on the extractions, so the whole serial chain stalls.
- **Fix:**
  - Decide the scope now:
    - Hash-dedupe boilerplate updates ("We are continuing to monitor...").
    - Extract the first and resolving update of each incident.
    - Extract any other update only if it passes a regex or gazetteer prefilter for provider names and time phrases.
  - State the budget as a formula, required GPU-hours = N_updates / measured throughput ≤ 60 h, and re-check it against the corpus size measured in week 2.
  - Measure throughput with batched decoding (llama.cpp `--parallel`).
  - Optionally, distil the LLM labels from 5k to 10k updates into a small PyTorch classifier (MiniLM size) and run it over everything. This also guarantees the PyTorch showcase (see C6).
  - Measure prefilter recall on the labelled set.
  - Add "reduce extraction scope" to the cut order.

### C3. Visitor traffic and no-op collector runs can exhaust Neon's 100 compute-hours
- **Section:** 8.4, 2, 5, 9
- **Lenses:** all five
- **Problem:** The "worst case adds ~30 CU-hours" figure for site reads is wrong:
  - Every wake keeps compute up for at least 5 minutes, so one revalidation every 10 minutes means at least 50% awake time.
  - ISR revalidates each route separately. About 250 service pages plus the API routes, hit by crawlers, can keep Neon awake all the time: 720 h × 0.25 CU ≈ 180 CU-h, against a limit of 100.
  - Search and assistant queries cannot be cached, and the budget ignores them.
  - The collector's 170 awake hours are mostly runs where nothing changed.
  - Free-tier autoscaling may go above 0.25 CU unless the limit is pinned [to verify].
  - The unit itself is unclear: section 2 says "compute-hours" while 8.4 counts CU-hours [to verify].
  - Usage cannot be read with SQL, so the "weekly check query" and "drops to hourly automatically" have no mechanism.
- **Why it matters:** Neon pauses mid-month as soon as the project gets attention. The site then falls back to a nightly laptop snapshot, which breaks done item 1 (data no older than 60 minutes).
- **Fix:** Make the static snapshot the primary read path, not the fallback.
  - At the end of each run, the collector writes small JSON snapshots: open incidents, freshness, per-service stats, edges. It publishes them to a force-pushed orphan `data` branch or a release asset, and the site reads only those.
  - Keep each host's ETag and content hash in the Actions cache. Connect to Neon only when something changed. Optionally batch upserts every few hours.
  - Pin Neon min = max = 0.25 CU.
  - Read usage through the Neon consumption API [to verify on Free], or drop the auto-slowdown entirely (ZO), since hourly runs also break the 60-minute freshness target.
  - Keep visitor search and RAG off Neon: use a static or in-browser index for the live slice (see M8).

### C4. Two databases, two writers of raw data, and independent IDs: derived results will not join
- **Section:** 5 (source of truth), 6, 7 step 5, 10 (roles)
- **Lenses:** DES, IR, IC, COMP, ZO
- **Problem:** The rule "No table has two writers" is false as written:
  - The backfill writes raw history straight into the VM, while the collector writes to Neon.
  - Each database issues its own serial `id`s. Derived rows (`extraction.update_id`, `duration_prediction.incident_id`, `chunk.source_id`) are keyed by VM IDs, so they point at the wrong Neon rows or none.
  - Nothing loads 24 months of history into Neon, because the collector only sees the latest 25 to 50 incidents.
  - The incremental pull is "by updated_at", but no table has that column. Timestamp cursors also skip rows that commit out of order.
  - The collector prunes raw rows that derived rows reference. The `collector` role cannot delete derived rows, so foreign keys either fail or cascade, and the collector becomes a second writer.
- **Why it matters:** These are silent data bugs, and they force a redesign in weeks 2 to 3.
- **Fix:**
  - Make natural keys (`service.slug`, `incident.external_id`, `update.external_id`) or deterministic UUIDv5 values derived from them the only cross-database identity. Never sync serial IDs.
  - Make the VM the raw source of truth: backfill to the VM; collector to Neon; the VM pulls with a `change_seq` bigserial cursor (with a small overlap) and upserts, append-only and never mirroring deletes.
  - Push derived rows only for incidents inside Neon's window. Key them by natural key with no foreign key across the prune boundary.
  - Let the `analysis` role sweep orphans.
  - Rewrite section 5 to describe these paths honestly.

### C5. Scope is sized for about 400 hours or more; the budget is about 200 (10 weeks at an unconfirmed 20 h/week)
- **Section:** 15, 2, 16
- **Lenses:** ZO, IR, IC, COMP
- **Problem:**
  - No task has an hour estimate.
  - Unbudgeted hand work comes to 30 to 40 h: 300 labels × 7 fields, 60 double labels, 50 (G4) + 30 (G2) checks, 100 RAG questions with gold IDs, 50 faithfulness checks, and a robots and terms check on 150 to 250 hosts.
  - Week 3 holds the full backfill, the labelling guide and all 300 labels.
  - Week 8 gives about 20 h to R3F glass, a fluid sim, GSAP and Lenis, five pages, a design system, quality tiers, a phone fallback and a performance budget on 3 devices. Realistically that is 60 to 100 h.
  - Weeks 4 → 5 → 6 form a strict serial chain.
  - The UI is the most visible deliverable, and it is built last.
- **Why it matters:** The schedule slips with no early signal, and the part reviewers see first gets squeezed.
- **Fix:**
  - Get an answer to open question 1 before day 1, then put hours on every row.
  - Apply the pre-cuts in M1 now.
  - Run the frontend as a parallel track of about 4 h/week from week 2, fed by each week's real data snapshot, and run it alongside the long GPU jobs.
  - Deploy a bare end-to-end page in week 2 and grow it weekly.
  - Plan for about 16 to 18 weeks at 20 h/week, or cut further.

### C6. The plan can end with no visible PyTorch work, breaking a hard constraint
- **Section:** 8.3 ("kept only if it beats (2)"), 16 cut order
- **Lenses:** ZO, IC
- **Problem:** The PyTorch survival model is in the cut order and is discarded if gradient boosting wins, which is a likely, honest outcome. The LLM runs in Ollama or llama.cpp, which is not PyTorch. After that, nothing PyTorch remains.
- **Why it matters:** A normal result fails one of the project's own required showcase items.
- **Fix:**
  - Move the PyTorch model to "Never cut".
  - Redefine "kept" to mean "used for live predictions". The PyTorch model is always trained, evaluated and reported, even when it loses.
  - Add the PyTorch distilled extractor from C2 as a second guaranteed PyTorch component.
  - Add every hard showcase item to "Never cut": the VM, SQL, RAG, the LLM, and one 3D scroll scene.

### C7. Permutation p-value floor plus Benjamini–Hochberg can make the map empty for arithmetic reasons
- **Section:** 8.2
- **Lenses:** DES, IR, IC, COMP (IC rated Critical, the rest Major; kept Critical because it decides headline number 2)
- **Problem:**
  - The test covers about 30 × 220 = 6,600 pairs, or about 20,000 if all three windows are tested.
  - With 10,000 permutations the smallest possible p is about 1e-4, but the first BH threshold is 0.05/6,600 ≈ 7.6e-6. No edge passes unless about 14 or more pairs all sit at the floor.
  - Separately, filtering on "≥3 co-occurrences" before BH filters on the test statistic, which breaks FDR control.
- **Why it matters:** A sparse true map reports zero edges, or the FDR claim is invalid.
- **Fix:**
  - Use permutations to estimate each pair's expected count, then take an analytic Poisson or binomial tail p-value. Alternatively, use sequential Monte Carlo (Besag–Clifford) with up to 1e6 permutations for promising pairs only.
  - Before BH, filter only on statistics independent of the null, such as the number of U events and D events. Apply "≥3 co-occurrences" as a display rule after BH.
  - Run BH once, at the frozen W, and state m.
  - Extend the section 13 synthetic test to the real m and event counts, and report the smallest planted effect that is recovered.

---

## Major

### M1. Several pieces should be cut now, and the cut order is not ranked by cost
- **Section:** 16, 3.1, 3.3, 8.1, 9, 10, 13
- **Lenses:** ZO, IR, IC
- **Problem:** The first cuts are tiny (Terraform for Neon, pattern C), while the expensive optional work is cut late or never: fluid sim, glass core, pattern B's crack effect, 150 to 250 services, service pages. Section 3.1 makes non-Statuspage adapters conditional, yet section 16 cuts them *last* (but see M12 on the clouds).
- **Fix:** Pre-cut now:
  - the Internet Archive fallback;
  - Terraform, or limit it to GitHub settings and secrets (the VM provisioning script already shows infrastructure as code);
  - extraction fields nobody reads (`regions`, `affected_components`, `customer_impact`, `confidence`), labelling only `upstream_named`, `stated_start_at` and perhaps `stage`;
  - the RAG date-from-question parser, replaced by UI date filters;
  - "≥90% coverage" and "mypy strict", keeping targeted tests for normalisation, idempotency, leakage and the null model.

  Re-rank the remaining cuts by hours saved: fluid sim → pattern A → pattern B effects → service pages → service list down to about 80 → fortnightly restore tests down to one.

### M2. The Neon storage estimate omits most of the bytes
- **Section:** 6 (storage estimate)
- **Lenses:** all five
- **Problem:** Only update text is counted. Over 24 months (about 375k updates) Neon would hold:
  - text, about 225 MB;
  - the duplicated `chunk.text`, about 225 MB;
  - halfvec embeddings, about 300 MB;
  - the HNSW index, about 300 MB;
  - the GIN index, 100 to 200 MB;
  - `incident_version.raw_jsonb`, 150 to 375 MB;
  - every extraction version (kept, never overwritten).

  The total is about 1.3 to 1.6 GB, against a 600 MB target and the 1 GB cap. Building HNSW on 0.25 CU may also crawl. It is also unstated whether `incident_version` stores every fetch or only hash changes.
- **Why it matters:** Writes fail after launch. The week-2 measurement comes too late to change the architecture.
- **Fix:**
  - Neon holds only what the live site needs: recent incidents, aggregates, edges, predictions and current extraction versions.
  - Versions, raw JSON, update-level vectors and postmortem full text stay in the VM.
  - If dense retrieval stays in Neon, use incident-level vectors only (first + last update, about 75k vectors, about 60 MB).
  - Store versions only when the hash changes.
  - Write the per-table size formula now, and set an alarm at 800 MB.

### M3. The dependency null model and window measure working hours and posting lag, not dependency
- **Section:** 8.2, 3.4
- **Lenses:** DES, IC, COMP
- **Problem:**
  - (a) Random circular offsets keep time of day only if they are whole days, and weekday patterns only if they are whole weeks. Both U and D cluster in deploy hours.
  - (b) The window counts only D starts *after* U. Starts are mostly posted times, and big clouds often post later than their downstreams, so true edges show negative lag.
  - (c) There is no control for internet-wide shocks (BGP, certificate, CrowdStrike-style events).
  - (d) Dependencies change over 8 years.
  - (e) Upstream-to-upstream links (AWS takes Datadog down) make an edge from D to Datadog really mean AWS.
- **Why it matters:** Edges become artefacts of shared schedules or posting delay.
- **Fix:**
  - Shift D by k × 7 days (k random in ±1..8).
  - Use a symmetric window [−W, +W]. Take direction from the pre-declared upstream/downstream groups, and report the lag distribution.
  - Exclude or down-weight time bins where more than K unrelated upstreams are in incident at once.
  - Report edges per period (≤2023 versus 2024+).
  - State the upstream-to-upstream confounding as a limitation, or test conditionally.

### M4. Edge validation and the window choice are ambiguous, and "precision" will be misread
- **Section:** 8.2 (validation), 12.2, 4 (G2)
- **Lenses:** DES, IR, IC, COMP
- **Problem:**
  - No criterion is given for choosing W, and it is unclear whether W is global or per pair.
  - It is unclear whether edges are fitted on 2017 to 2023 and checked on 2024 to 2026, or refitted.
  - It is unclear which data the published map uses.
  - Stated-upstream labels exist only where a provider names its vendor, and they come from an LLM that is about 80% accurate. Real but unnamed edges therefore count as false positives.
  - Free-text mentions ("AWS us-east-1", "our cloud provider") are never mapped to `service.id`, so precision and recall cannot be computed at all.
- **Fix:**
  - Pre-register the decisions now. For example: "W maximises recall of stated pairs on 2017 to 2023; BH at the chosen W only; edges fitted on ≤2023 and evaluated against 2024 to 2026 stated pairs; the published map is refitted on all years with the frozen W".
  - Rename the metric "agreement with provider-stated dependencies (lower bound on precision)".
  - Add 20 edges checked by hand against public documentation.
  - Report the share of providers that ever name an upstream.
  - Add a `provider_alias(alias, service_id)` table. Unmapped mentions become `unknown`.

### M5. Week 1 is overloaded, and G3 needs data scheduled for week 3
- **Section:** 4, 15
- **Lenses:** ZO, IR, DES, COMP, IC
- **Problem:** Week 1 holds roughly 40 to 60 h of work:
  - finding and checking more than 150 status pages;
  - robots and terms checks per host;
  - 80 hand labels;
  - toolchain setup and three sign-ups;
  - a prior-work search.

  G3 needs history for upstream and downstream services, but the backfill is in week 3. The 20 G3 pilot incidents are unspecified, so the obvious picks (famous cascades: AWS 2021, Fastly, CrowdStrike) would pass trivially.
- **Fix:**
  - Run G1 on 80 Statuspage services, the plan's own stop line.
  - Write a throwaway pilot backfill (the 30 upstream services plus about 50 downstream) for week 1.
  - Pre-register G3 as a random sample of 20 major or critical upstream clusters, drawn with a fixed seed and date range, using the week-shift null. Record the effect size next to p.
  - Move G4 to week 2.
  - Allow week 1 to use half of the buffer week.

### M6. Extraction evaluation: no second labeller, test set reused for tuning, too few positives
- **Section:** 8.1, 4 (G4), 15 (week 3)
- **Lenses:** all five
- **Problem:**
  - "60 double-labelled" needs a second person, and there is only one builder.
  - The same 300 labels serve G4, prompt iteration and the headline F1, so the prompt is tuned on the test set.
  - Only about 1 to 3% of updates name an upstream, so a random sample of 300 has about 5 positives, and the key field's F1 is noise.
  - G4's 80% is dominated by null cases.
  - `stage` duplicates the Statuspage `status` field.
- **Fix:**
  - Split the labels into dev (about 100: G4 plus prompt and model choice) and a sealed test set (about 200), labelled before any tuning and scored once.
  - Oversample keyword hits for `upstream_named`, and reweight precision and recall to the population.
  - Measure G4 on positives.
  - Either recruit one volunteer for the 60 items (for example one of the three feedback people), or do a blind re-label after at least 2 weeks and report it as intra-rater agreement.
  - Take `stage` from the source field.

### M7. The duration target and its metrics are underspecified
- **Section:** 8.3
- **Lenses:** DES, IR, IC, COMP
- **Problem:**
  - `resolved − stated_start` falls back to `created_at`, which mixes two label definitions whose offset depends on each provider's writing style.
  - At first-update time, part of that duration has already passed.
  - Median absolute error and interval coverage are undefined for censored rows.
  - Incidents left unresolved for weeks have no handling rule.
  - The model choices are unnamed: the embedding model, the gradient-boosting library, the hazard-net time bins, and how p10, p50 and p90 are derived.
- **Fix:**
  - Predict remaining time from the first post, `resolved_at − first_update.created_at`. Report stated-start analysis as descriptive only.
  - Compute median absolute error on uncensored rows (log minutes). Add Kaplan–Meier coverage within predicted-quantile bins, and report the censoring rate.
  - Cap stale incidents with a stated rule.
  - Name the choices, for example: bge-small-en-v1.5; XGBoost `survival:aft` or scikit-survival GBSA; 30 log-spaced bins from 5 min to 7 days; quantiles by inverting the CDF.

### M8. Live predictions and embeddings arrive only after the laptop runs, after most incidents resolve
- **Section:** 5 (laptop-off rule), 8.3, 9
- **Lenses:** COMP, IC
- **Problem:** "How long will it last?" and "Is it upstream?" are questions about open incidents, which mostly resolve within hours. Laptop scoring arrives after that. New updates have no vectors, so "current" RAG falls back to full-text search only. The second audience goal is not met live.
- **Fix:**
  - Train on the laptop.
  - Export the gradient-boosting model, and the PyTorch model via ONNX, plus a CPU MiniLM. Score and embed the handful of new updates per run inside the Actions collector on CPU.
  - Answer "is it upstream now?" with snapshot logic (open upstream incidents × frozen edges), not RAG.
  - If this is rejected, state plainly that predictions are offline only.

### M9. GitHub Actions schedules stop after 60 days without repository activity, and cron is unreliable
- **Section:** 1 (done item 1), 2, 7, 12.5
- **Lenses:** DES, IR, ZO, IC, COMP
- **Problem:**
  - GitHub disables scheduled workflows in public repositories after 60 days without activity [general knowledge; to verify]. reviewers looking months later would see a stale site.
  - `:00` and `:30` crons are often delayed or skipped, and skipped runs do not count as failures, so "share of runs succeeding" overstates health.
  - A run counts as successful with up to 20% of hosts failing.
  - Actions terms on scraping-style use: [to verify].
- **Fix:**
  - The C3 snapshot commit is repository activity; verify that bot commits count, or add a monthly keep-alive.
  - Schedule the cron at `7,37 * * * *`.
  - Measure success as completed runs ÷ expected slots, report the host-level success rate, and redefine done item 1 as "p95 freshness ≤ 60 min over 30 days".
  - Show a stale banner when the last run is more than 90 minutes old.

### M10. The live assistant's per-IP limit has nowhere to keep its counters, and the hosted-LLM path is fragile
- **Section:** 9, 4 (G7)
- **Lenses:** DES, IR, IC, COMP, ZO
- **Problem:**
  - Vercel functions keep no state. Counters in Neon wake it on every request; counters in memory do nothing. One scraper can drain the shared free quota and, through Neon, pause the whole site.
  - G7 does not check the free tier's terms on public apps or data use.
  - Embedding queries inside the serverless function is unresolved.
- **Fix:**
  - Make the G7 fallback the default: retrieval plus 20 curated, cited, precomputed answers. A hosted LLM becomes a stretch goal, used only on cache misses, behind a global daily cap and with a terms check in G7.
  - Optionally, embed queries in the browser (transformers.js MiniLM), and offer an opt-in WebLLM on the assistant page only. This needs no key, quota or server.
  - Never cache "current" answers.

### M11. The VM path on Windows 11 Home and the host–VM–GPU wiring are undecided
- **Section:** 10, 16, 18 (question 4)
- **Lenses:** DES, IR, ZO, IC, COMP
- **Problem:**
  - VirtualBox runs in slow mode when VBS or Hyper-V features are on (common by default, and on whenever WSL2 is used). Docker inside that VM adds a third layer.
  - It is unspecified how GPU jobs on the Windows host reach Postgres in the VM (port forward, auth, address).
  - The "nightly" step order, the scheduler, and handling of a half-finished push are unspecified, so Neon could end up with new edges but old predictions.
- **Fix:**
  - Decide in week 1, defaulting to WSL2 Ubuntu (a real VM) with native Postgres, provisioned by one idempotent cloud-init or shell script. Use WSL CUDA so GPU jobs run in the same Linux environment, and forward 5432 to localhost only.
  - For a stronger VM showcase, boot an Ubuntu cloud image under QEMU in CI with the same cloud-init and run the restore test there [KVM on standard runners: to verify].
  - Keep Vagrant + VirtualBox only if it runs near native speed.
  - Write one `sync` command with a fixed order: pull → GPU extract and embed → analysis → push. Push each derived table in one transaction under a `release_id` pointer row that the site reads.

### M12. The most important upstreams (AWS, Azure, GCP) are not on Statuspage and are treated as optional
- **Section:** 3.1, 3.2, 16
- **Lenses:** COMP
- **Problem:** The big clouds need custom adapters, which section 3.1 adds only "if thin". Their public history may also fail the "≥2 years" rule [to verify].
- **Why it matters:** A dependency map without the clouds is the first thing a reviewer would question.
- **Fix:**
  - Make the GCP `incidents.json` adapter and one AWS adapter non-cuttable.
  - Give upstreams their own inclusion rule (shorter history allowed).
  - Check their history depth in week 1 under G1.

### M13. Reproducibility from "one command" conflicts with not publishing raw data
- **Section:** 1 (done item 2), 3.5
- **Lenses:** DES, ZO, COMP
- **Problem:** Outsiders cannot get the raw data, and providers edit or delete their history, so re-crawling gives different numbers.
- **Fix:**
  - Publish a derived snapshot (natural keys, timestamps, content hashes, labels, extraction outputs, no full text) with a recorded hash.
  - Define "reproduce" as running from that snapshot.
  - Mark the raw-to-snapshot commands as builder-only.

### M14. Frontend performance targets are at risk on integrated graphics, and tiering by GPU name is brittle
- **Section:** 11.2, 11.3
- **Lenses:** IC, COMP, ZO
- **Problem:**
  - A transmission glass material re-renders the scene, and the fluid sim runs several passes. Both together at ≥55 fps on the integrated GPU is unlikely.
  - GPU renderer strings are masked, so detection by name fails.
  - Hybrid laptops default the browser to the iGPU, so discrete-GPU test results are not representative.
  - Scroll-scrubbed video stutters on iOS unless every frame is a keyframe.
  - It is unclear what pattern A's glass core encodes, which may break "every visual encodes data".
  - The "mid-range phone" is not named.
- **Fix:**
  - Run the fluid at a 128 to 256 grid and reuse its texture as a fake refraction background, with no second scene pass.
  - Choose tiers by measured frame time (drei `PerformanceMonitor` / `AdaptiveDpr`).
  - Use an image sequence or an all-intra encode for phones, or a static image.
  - Prototype glass + fluid on the integrated GPU in week 2.
  - Define what pattern A encodes, or drop it.
  - Name the phone, or name a Lighthouse throttling profile.
  - Keep 3D lazy-loaded to stay within the 350 KB budget.

### M15. The home-page story depends on a statistical result that may fail
- **Section:** 11.5 (home), 16 (fallback product)
- **Lenses:** IC
- **Problem:** "Replay of one real cascade" collapses late if G3 or the edges fail, after the scroll work is done.
- **Fix:** Pick the replay from a provider-stated cascade: downstream pages that explicitly name the upstream outage, with links. That story stays true whatever the statistics show, and the statistical map becomes an added layer.

### M16. Status pages measure disclosure, not reliability: bias and reputational risk
- **Section:** 3.2, 11.5 (service pages), 14
- **Lenses:** DES, IC, COMP
- **Problem:**
  - Providers choose what to post, and small vendors under-report.
  - The ≥2-year rule excludes services that vanished (survivorship).
  - Per-company "reliability stats" invite false rankings and provider objections.
  - Company logos raise trademark questions.
- **Fix:**
  - Label the figures "disclosed incidents".
  - Show no cross-company rankings.
  - State the biases in Methods.
  - Normalise by each service's own reporting rate.
  - Use names, not logos.

### M17. Schema gaps that block the stated algorithms
- **Section:** 6, 3.4, 8.2
- **Lenses:** IR, DES, IC
- **Problem:**
  - Clustering needs "overlapping components", but no table stores components, and backfill has only final components.
  - There is no `updated_at` or `change_seq` column (see C4).
  - There is no alias table (see M4).
  - `dependency_edge` has no key, method version or lag columns.
  - `label` has no uniqueness rule.
- **Fix:**
  - Add `incident_component(incident_id, name)` from the first update where available, and cluster on time alone when components are missing.
  - Add `change_seq` and `provider_alias`.
  - Give `dependency_edge` the key `(upstream, downstream, window_min, computed_at)` plus `method_version` and `lag_median`.
  - Make `label` unique on `(update_id, labeller)`.

### M18. The PyTorch build on Blackwell is not pinned
- **Section:** 16, 13, 4 (G5)
- **Lenses:** IR
- **Problem:** The NVIDIA GPU (Blackwell, sm_120) needs CUDA 12.8+ wheels (PyTorch 2.7+). "A recent CUDA build" is too vague to act on.
- **Fix:** Pin the `cu128` index URL and the torch version in `pyproject.toml` for uv, and make G5 test exactly that.

---

## Minor

1. **Section 6:** `service.group` is a reserved SQL word; rename it to `role`. (DES, IR, IC, COMP)
2. **Sections 3.5 and 7:** Many Statuspage custom domains share Atlassian or CDN front ends, so a per-host limit at concurrency 8 can still trigger 429 errors during backfill. Add a global cap of about 5 req/s. Check whether `api/v2/incidents.json` already embeds the updates, which would make per-incident fetches unnecessary on the 30-minute path. (DES, IC, COMP)
3. **Section 10, backups:** Dumps go to the same physical disk. Keep an encrypted copy in a free private GitHub repo or release. One logged restore test is enough to show the skill; a fortnightly cadence is not needed. (DES, ZO)
4. **Section 10, Terraform:** Name the state-encryption tool (age or sops) and where the key is kept. The Neon provider is community-maintained. The GitHub provider needs a PAT, which is another secret to manage. (all)
5. **Section 9:** Pin one embedding model and revision across the laptop, Actions, serverless and the browser. Add a test that the same text gives cosine ≈ 1 in each runtime. (DES, IC, COMP)
6. **Section 9:** The live corpus covers only 24 months. History questions must abstain on the live site, or the assistant must state its scope. Include such questions in the unanswerable set. (IC)
7. **Sections 10 and 13, security:** In the public repository, never expose the Neon write secret to fork PRs. Use `pull_request`, never `pull_request_target`, and keep secrets out of CI jobs. (COMP)
8. **Section 14:** "Employee names are not shown" has no detection rule. Show only titles and the first 300 characters, with a regex or NER pass, and review the curated answers by hand. (IR)
9. **Sections 1 and 14:** Mark "Vercel Hobby non-commercial covers a portfolio project" as [to verify]. (COMP)
10. **Section 12:** The "six headline numbers" are about 20 metrics. Define "pre-registered" as committed before analysis, and cite the commit hash. (COMP)
11. **Section 3.4:** The backfill-exclusion rule uses the LLM-extracted `stated_start_at`, which makes ingestion depend on extraction. Make that ordering explicit, or base the rule on provider timestamps. (COMP)
12. **Section 8.2:** About 6,600 pairs × 10,000 permutations runs fine in vectorised numpy. Say so, so nobody builds a job queue. (ZO)
13. **Section 11.1:** The tool names (ui-ux-pro-max, impeccable, motion skills) mean nothing to outside readers. Remove them from the public plan and README. (ZO, COMP)
14. **Section 11:** The palette, typography and layout stay undecided until week 8. Fix them alongside the week-2 test page. (IR)
15. **Section 8.4:** It does not say who commits the static fallback snapshot. If the laptop does, the snapshot goes stale while the laptop is off. This is solved by C3. (DES, IR)
16. **Section 18:** Questions 1 (hours), 3 (public repo) and 4 (VM type) block day 1. Answer them before week 1 starts. (IR)

---

## Already solid

- **Pre-registered go/no-go gates with fixed fallbacks (section 4).** The thresholds are set before any data is seen.
- **Time-based splits (section 8.3).** Train ≤2023, validate 2024, test 2025 to 2026, with no random splits. Baselines come first, and losses are reported.
- **Careful wording (sections 8.2 and 14).** Edges are called "statistically associated", never "caused by". The plan avoids claiming causation.
- **The data-semantics traps table (section 3.4).** It covers posted time versus start time, backfilled incidents, edits, time zones, split events and severity vocabularies.
- **Extraction design.** Extractions are idempotent and versioned, never overwritten, and the model may answer `unknown`.
- **Polite collection.** Requests are rate-limited, conditional and backed off, robots.txt is respected, and only excerpts are shown, with links.
- **Zero-spend discipline.** Every service is checked as card-free with hard caps.
- **RAG security.** No side-effect tools, escaped output, a link allowlist and injection tests.
- **Accessibility.** Reduced motion, a table equivalent for every chart, and results visible without playing any animation.
- **Testing.** A synthetic calibration test for the null model and idempotency tests.
