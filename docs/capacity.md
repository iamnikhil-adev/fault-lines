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

Still unmeasured: Vercel invocations and transfer, and Worker requests per day (both read from the providers' dashboards). The Worker's cron is stopped, so it runs only for API requests.
