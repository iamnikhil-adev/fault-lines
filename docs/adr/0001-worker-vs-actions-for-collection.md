# 0001. Collect with a Cloudflare Worker (later an Appwrite function), not GitHub Actions

Status: accepted (the builder, 2026-12-02: "Accept Worker").

Context: the live collector must poll status pages every few minutes. GitHub's terms bar using Actions as a general scheduler or compute host for unrelated services, and cron on Actions can lag by tens of minutes.

Decision: collection runs on Cloudflare Workers cron (30 shards a minute); Actions run only CI and the daily publication job. An Appwrite hourly collector was added as the live source with the Worker as the backup.

Consequences: G10 (CPU p95 22.1 ms against the 10 ms line) failed as written and was accepted (docs/deviations.md). The Worker keeps no secrets beyond the Neon write role.
