# 0002. Serve static snapshots, not live reads from Neon

Status: accepted.

Context: Neon's free tier gives about 100 compute hours a month; every visitor query would wake the database and burn that budget.

Decision: the Worker builds a versioned JSON snapshot after each ingest and serves it from KV with cache headers; the site reads only snapshots. Neon is written by the collector and read by the daily job.

Consequences: data is as fresh as the last snapshot (the freshness endpoint reports it). No per-visitor database load. Kubernetes, Kafka, microservices and a separate Redis for the live site are unnecessary at this load and are not used.
