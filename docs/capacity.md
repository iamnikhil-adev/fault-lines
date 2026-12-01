# Capacity and measured numbers

Filled with measured values as steps finish (PLAN 11.8). Estimates in PLAN 6.2 are replaced here.

## Recovery time (step 2.8)

| Date | Database | Encrypted backup | Restore time | Row counts |
|---|---|---|---|---|
| 2026-12-02 | VM, 20 tables, about 44 kB dump (almost empty) | pg_dump custom format, age encrypted | under 1 s | equal in all 20 tables |

This is not the real RTO: the database holds almost no data yet. Re-measure after the full backfill (step 2.4). Dumps over 100 MB are pushed as 90 MB parts because GitHub refuses larger files; the backups repository will also grow with every nightly copy, so check its size monthly against GitHub's limit.
