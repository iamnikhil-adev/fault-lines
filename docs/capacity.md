# Capacity and measured numbers

Filled with measured values as steps finish (PLAN 11.8). Estimates in PLAN 6.2 are replaced here.

## Recovery time (step 2.8)

| Date | Database | Encrypted backup | Restore time | Row counts |
|---|---|---|---|---|
| 2026-12-02 | VM, 20 tables, about 44 kB dump (almost empty) | pg_dump custom format, age encrypted | under 1 s | equal in all 20 tables |

This is not the real RTO: the database holds almost no data yet. Re-measure after the full backfill (step 2.4). Dumps over 100 MB are pushed as 90 MB parts because GitHub refuses larger files; the backups repository will also grow with every nightly copy, so check its size monthly against GitHub's limit.

## Retrieval indexes (step 5.1, 2026-12-02, partial data)

| Item | Value |
|---|---|
| Chunks (one per incident update; 44 of 75 pilot services loaded) | 21,142 |
| Embeddings, bge-small-en-v1.5 rev 5c38ec7c, halfvec(384) | 21,142 in about 90 s on the RTX GPU |
| HNSW index | 21 MB |
| GIN full-text index | 5.6 kB per 1,000 chunks, 5.6 MB total |
| Table `embedding` with index | 41 MB; table `chunk` with indexes 20 MB |

The corpus will be larger after the full backfill; sizes are re-measured then.

## Full-load sizes (step 2.4 and 5.1, 2026-12-03)

| Item | Value |
|---|---|
| VM database, all tables and indexes | 1,875 MB |
| Chunks (one per incident update) | 439,163, table with indexes 389 MB (GIN full-text 60 MB) |
| Embeddings, bge-small-en-v1.5, halfvec(384) | 439,163, table with indexes 858 MB (HNSW 423 MB) |
| Incidents loaded | 134,837 from 271 services; the last 12 months hold 15,864 incidents and 58,626 updates, so the Neon seed (step 2.6) is small |

The VM figure is for the whole history with text and embeddings; Neon holds only the live subset.

## Neon against free limits (step 5.6, 2026-12-10)

| Resource | Measured | Free limit |
|---|---|---|
| Compute | 14.3 CU-h from 12-01 to 12-10 (51,493 compute seconds), about 46 CU-h a month at that rate | 100 CU-h/month |
| Storage | database 85 MB (84,656,128 bytes) | 1 GB |

## Collector runs (read 2026-12-11)

| Item | Value |
|---|---|
| Host reads that succeeded, 519 runs from 12-02 11:00 to 12-11 03:50 UTC | 60,510 of 61,107 (99.0%); 478 failed, 119 skipped by the circuit breaker |
| Hourly runs completed since 12-09 12:00 UTC | 40 of 40 hours |
| Share of reads answered 304 | not recorded |

Query: `select count(*), sum(hosts_ok), sum(hosts_failed), sum(hosts_skipped_breaker) from ingest_run` on Neon.

## The other rows of PLAN 11.8 (read 2026-12-11)

| Resource | Measured | Free limit |
|---|---|---|
| Worker requests | 1,416 to 1,442 a day while the minute cron ran (12-05 to 12-08); 2 to 10 a day since it stopped; no errors | 100,000/day |
| Worker CPU p95 | 14 to 17 ms a day while collecting (12-05 to 12-08): over the limit the plan named, though no run failed | 10 ms |
| KV writes | 966 to 1,080 a day while collecting: **over the limit on 12-07 and 12-08**; 1 or 2 a day since | 1,000/day |
| Vercel (Nov 11 to Dec 11) | 34 function invocations, 0.14 GB transfer, 4,176 CDN requests | 1M invocations, 100 GB |
| Actions | CI and the daily job on a public repository | free |

Sources: Cloudflare GraphQL analytics, `vercel billing usage`. The two overruns belonged to the Worker's own collector, now stopped; they would return if its cron were restored.
