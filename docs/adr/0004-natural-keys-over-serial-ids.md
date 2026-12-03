# 0004. UUIDv5 natural keys, not serial ids

Status: accepted.

Decision: every incident and update key is a UUIDv5 of its identifying parts (collector/normalise.uid). The Worker, the laptop backfill and Neon all compute the same key, so re-ingesting is an upsert and the databases agree without coordination. Rows carry `change_seq` and a content hash for incremental `sync`.

Consequences: no sequence conflicts between Neon and the VM; keys cannot be reordered by insert order.
