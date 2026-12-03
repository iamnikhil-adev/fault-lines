# 0006. Redis only for the local assistant

Status: accepted.

Decision: Redis caches local assistant answers (key: question hash, filters and release id; 7-day TTL). The public site uses static snapshots and a precomputed keyword index and curated answers, so no Redis is exposed.

Consequences: a new release never returns an old cached answer; the live assistant is reproducible only by the builder (it needs the local model).
