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
