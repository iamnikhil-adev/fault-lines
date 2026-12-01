# Decisions (newest last)

## 2026-12-01

- 0.1: commits use the GitHub noreply address (repo-local git config), so no private email enters the public history.
- 0.1: `.gitignore` follows PLAN 17 (all of `data/` ignored) with exceptions for the small files the guide says to commit.
- 0.3: use the installed WSL distro `Ubuntu` (26.04), not a new `Ubuntu-24.04`. PLAN 12 says `-d Ubuntu`; the guide (A4/2.7) says `Ubuntu-24.04`; the plan wins. Scheduled task in 2.7 must use `-d Ubuntu`.
- 0.3: PostgreSQL 16 comes from the PGDG repository (Ubuntu 26.04 ships 18).
- 0.4: torch is in the `ml` dependency group so CI does not download it. Commits run from WSL so pre-commit hooks work.
- 1.0: PLAN 8.2 defines a per-pair test, but G3 pools 20 clusters. The pooling, W = 60 min, seed 20261201 and dispersion test are fixed in `preregistration.md` Part 2, written before any incident data was fetched. The builder may object before 1.4; after G3 is computed it cannot change.

### Open issues in PLAN v3 (Worker and caching sections were not re-reviewed)

Not changed yet; each must be settled before the step named. Limits checked by web search of Cloudflare docs on 2026-12-01.

1. **Neon compute (before 2.5). Most serious.** PLAN 5 assumes ~2 Neon wakes/hour (~44 CU-h). The Worker runs every 3 minutes and (guide 2.5) writes one `ingest_run` row per run, so Neon would never idle 5 minutes: ~720 awake hours x 0.25 CU = ~180 CU-h, over the 100 limit. Proposed fix: buffer run records and changed rows in KV and write to Neon once per 30-minute cycle.
2. **KV writes (before 2.5).** Free limit is 1,000 writes/day (https://developers.cloudflare.com/kv/platform/limits). PLAN 11.8 expects ~500, but 480 runs/day each writing host state, a snapshot and the `latest` pointer is ~1,440. Proposed: write only on change, one state key per shard, no separate write when nothing changed. Fix 1's buffer must fit in the same budget.
3. **Edge cache on workers.dev (before 2.5).** Cloudflare's docs say Cache API operations have no effect in some preview/`workers.dev` contexts, and a custom domain is out of scope. PLAN 11.1 row 2 may not work as written. Verify at G10; Cloudflare's newer Workers Caching is a candidate.
4. **Release pickup (before 2.5).** PLAN 5 says Neon is write-only on the live path, yet the Worker must "pick up the new release". It needs either a Neon read or a GitHub asset fetch; name one. Parsing release aggregates and tree JSON also costs CPU.
5. **G10 under-measures (1.9).** The test fetches and parses feeds only; the real run also writes to Neon and builds the snapshot within 10 ms. Include both in G10 or treat its result as a lower bound.
6. **`ingest_run.cpu_ms` (before 2.2).** A Worker cannot measure its own CPU time; take it from Workers analytics.
- 1.1: Atlassian Statuspage hosts serve `robots.txt` with `Disallow: /api/`, so PLAN 3.1's `api/v2/incidents.json` is off limits there (A4 and PLAN 3.5 win). Platform detection and collection on those hosts use `history.json` and `incidents/{id}.json`, which are allowed. The live path in 2.5 must do the same (or `history.atom`): re-check shard size and the 50-subrequest budget.
- 1.1: while debugging, the agent fetched `githubstatus.com/api/v2/status.json` and `/api/v2/incidents.json` once each without applying robots.txt. The data was only printed, not stored. All collector code goes through `Fetcher.get`, which enforces robots.txt.
- 1.1: probed with user agent `FaultLinesResearch/0.1` (no repo URL: the repo does not exist yet and open question 5 is unanswered).
- 1.1: the first seed (326 hosts) gave only 62 classic Statuspage services, under G1's 80, so a second batch of 222 hosts was added before any history was measured. The G1 threshold is unchanged.
- 1.1: terms of use are marked "not individually reviewed" for every host. Review is required before the service list is final (2.1).
- 1.3: AWS source is the public history feed `history-events-us-west-2-prod.s3.amazonaws.com/historyevents.json` (gzip JSON, the data behind the Health Dashboard history). Observed depth 2026-01-28 to 2026-11-15, under the 1-year rule, so G1's AWS condition is not met today; the PLAN 4 fallback (map without AWS history, stated) applies unless the builder knows a deeper source. The adapter is still built (never cut) and history accumulates.
- 1.3: Google Cloud `incidents.json` reaches only 2026-02-27, so history comes from the per-product history pages (HTML, back to 2021-12-07). PLAN 3.1 assumed `incidents.json`; the 2.3 GCP adapter must parse the history and incident pages for backfill. 2021-12 also means GCP cannot contribute to 2019-2021 in G3 or the window choice.
- 2026-12-02: the builder decided not to publish `docs/history/` (private planning notes). It stays on disk, is git-ignored (a change from guide step 0.1) and was removed from all local commits with `git filter-branch` before any remote existed. Check passed: `git log --all --name-only` shows no path under `docs/history/`. Commit hashes changed; the pre-registration commit is now `99fce21` (was `47b5eb9`), same file content and order.
- 2026-12-02: the builder asked for the whole guide to be worked continuously with no change to the plan or its rules; `PROGRESS.md` now records step times.
- 1.2: depth is measured by walking `history.json` outward from the page's creation date, stopping after a year of empty pages, so a longer quiet gap would understate depth.
- 1.2 (PLAN 20, embedded updates): on Atlassian Statuspage hosts the `api/v2` feed is disallowed by robots.txt, so per-incident fetches are needed there. On the compatible host sampled, all 25 incidents embed their updates (`results/cloud_depth.json`).
- 1.2 (PLAN 20, backfill flag): no backfill field in the sampled incident records (`results/statuspage_fields.json`), so the timestamp-only exclusion of PLAN 3.4 applies.
- 2.2: migrations are split into `infra/migrations/shared` (VM and Neon) and `.../vm`. `change_seq` is set by a trigger, which gives PLAN 6.1's behaviour for every writer. Added beyond PLAN 6.1: `event_cluster_member`, `job.run_after` (retry backoff), `sync_cursor`. `ingest_run.cpu_ms` is nullable. Tested on a throwaway pgvector/pg16 container (`infra/test_migrations.sh`), not yet on the VM or Neon.
- 1.8: G9 skipped, WSL2 default (VirtualBox not installed). Revisit only if the builder installs it.
- 1.4: the bulk pilot fetch (tens of thousands of requests) waits for the user agent wording (H1 question 3) and a decision on the unreviewed terms of use. The probes so far were a few requests per host.
- 2.3: fixtures copy the real field structure but use made-up text. Guide 2.3 says "saved from real responses"; PLAN 3.5 says raw responses are never published and this repository is public, so the plan wins. Live check on 2026-12-02 (counts only, nothing stored): 15 GitHub, 7 DigitalOcean (the other 8 sampled were skipped as maintenance), 25 compatible-feed, 8 Google Cloud and 30 AWS incidents normalised with 0 quarantined.
- 2.3: canonical impact mapping. Google Cloud severity low/medium/high -> minor/major/critical. AWS highest status code 0/1/2/3 -> none/minor/major/critical; an AWS event is resolved when its summary starts with "[RESOLVED]". Neither mapping is defined by PLAN.
- 2.3: first-update components exist only for Statuspage. Google Cloud and AWS list affected products only as a final value, which PLAN 3.4 forbids as a feature, so they are left empty. `incident.backfilled` is set by the PLAN 3.4 timestamp rule.
- 2.3: the Google Cloud adapter reads `incidents.json`. Backfill older than that feed needs a parser for the HTML history and incident pages (see 1.3); it is part of the 2.4 work and is not written yet.
- 1.4: the pilot uses the full migrated schema, not a separate `pilot` schema (less code; the same tables are needed in 2.2). Pilot selection: all classic-Statuspage upstreams with at least 2 years (up to 30), 50 downstreams sampled with seed 20261201 from those whose history starts by 2018-12, plus the Google Cloud and AWS feeds. `collector/backfill.py` and `collector/load.py` are tested but have not fetched anything yet.
- 3.1: the labelling rules for integrations, multiple providers, unlisted vendors and time zones are choices PLAN does not specify; the builder should read the guide before H7 and object then, not after labelling starts.
- 3.4: "retry up to 3 times" means 4 attempts in total; backoff is 60 s doubling with jitter.
