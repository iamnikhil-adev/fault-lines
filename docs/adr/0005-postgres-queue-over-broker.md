# 0005. A Postgres job table, not a message broker

Status: accepted.

Decision: background work (extraction, embeddings) uses a `job` table claimed with `FOR UPDATE SKIP LOCKED`, leases, heartbeats, retries and a `failed` state (`make jobs-status`).

Consequences: one fewer service to run and back up; throughput is bounded by the local model (about 80 extractions a minute measured), not by the queue. The 10,000-update distillation run used it.
