// Buffered writes to Neon (decision 2026-12-02): changed rows wait in KV and are flushed about
// every 30 minutes by shard 0, so Neon wakes at most twice an hour. Each flush also writes one
// ingest_run row, which is the freshness heartbeat the daily job reads.
import type { KV } from "./collect";
import type { Incident, Quarantined } from "./normalise";

export type Statement = { text: string; params: unknown[] };
export type Sql = (statements: Statement[]) => Promise<void>; // one transaction
export type Pending = { incidents: Incident[]; quarantine: Quarantined[] };
export type RunSummary = {
  shard: number;
  startedAt: number;
  hostsOk: number;
  hostsFailed: number;
  hostsSkippedBreaker: number;
};

export const SHARDS = 30; // G10 fallback: ~10 hosts per run (30 shards, one per minute, a 30-minute cycle)
const pendingKey = (shard: number): string => `pending:${shard}`;
const EMPTY: Pending = { incidents: [], quarantine: [] };

/** Queue changed rows for the next flush; writes KV only when there is something to queue. */
export async function addPending(
  kv: KV,
  shard: number,
  incidents: Incident[],
  quarantine: Quarantined[],
): Promise<number> {
  if (incidents.length === 0 && quarantine.length === 0) return 0;
  const old = await kv.get(pendingKey(shard));
  const pending: Pending = old ? (JSON.parse(old) as Pending) : structuredClone(EMPTY);
  // a newer copy of the same incident replaces the queued one
  const byId = new Map(pending.incidents.map((i) => [i.uid, i]));
  for (const incident of incidents) byId.set(incident.uid, incident);
  pending.incidents = [...byId.values()];
  pending.quarantine.push(...quarantine);
  await kv.put(pendingKey(shard), JSON.stringify(pending));
  return 1;
}

const INCIDENT = `insert into incident (uid, service_slug, external_id, title, impact_raw, impact,
  created_at, resolved_at, backfilled, ingest_mode, first_seen_at, available_at, content_hash)
  values ($1, $2, $3, $4, $5, $6, $7, $8, $9, 'live', now(), now(), $10)
  on conflict (service_slug, external_id) do update set title = excluded.title,
  impact_raw = excluded.impact_raw, impact = excluded.impact, created_at = excluded.created_at,
  resolved_at = excluded.resolved_at, backfilled = excluded.backfilled,
  content_hash = excluded.content_hash
  where incident.content_hash is distinct from excluded.content_hash`;
const UPDATE = `insert into incident_update (uid, incident_uid, external_id, status, body,
  created_at, first_seen_at, available_at, content_hash)
  values ($1, $2, $3, $4, $5, $6, now(), now(), $7)
  on conflict (incident_uid, external_id) do update set status = excluded.status,
  body = excluded.body, created_at = excluded.created_at, content_hash = excluded.content_hash
  where incident_update.content_hash is distinct from excluded.content_hash`;
const COMPONENT = `insert into incident_component (incident_uid, name) values ($1, $2)
  on conflict do nothing`;
const QUARANTINE = `insert into quarantine (source, service_slug, reason, payload)
  values ($1, $2, $3, $4)`;
const RUN = `insert into ingest_run (shard, started_at, finished_at, hosts_ok, hosts_failed,
  hosts_skipped_breaker, rows_new) values ($1, $2, $3, $4, $5, $6, $7)`;

export function statements(pending: Pending, run: RunSummary, finishedAt: number): Statement[] {
  const out: Statement[] = [];
  for (const i of pending.incidents) {
    out.push({
      text: INCIDENT,
      params: [
        i.uid,
        i.service,
        i.external_id,
        i.title,
        i.impact_raw,
        i.impact,
        i.created_at,
        i.resolved_at,
        i.backfilled,
        i.content_hash,
      ],
    });
    for (const u of i.updates) {
      out.push({
        text: UPDATE,
        params: [u.uid, i.uid, u.external_id, u.status, u.body, u.created_at, u.content_hash],
      });
    }
    for (const name of i.components) out.push({ text: COMPONENT, params: [i.uid, name] });
  }
  for (const q of pending.quarantine) {
    out.push({ text: QUARANTINE, params: [q.source, q.service_slug, q.reason, q.payload] });
  }
  out.push({
    text: RUN,
    params: [
      run.shard,
      new Date(run.startedAt).toISOString(),
      new Date(finishedAt).toISOString(),
      run.hostsOk,
      run.hostsFailed,
      run.hostsSkippedBreaker,
      pending.incidents.length,
    ],
  });
  return out;
}

/** Write every shard's queue to Neon in one transaction, then empty the queues that had rows.
 * If Neon is unreachable the queues stay and the next flush retries (idempotent upserts). */
export async function flush(
  kv: KV,
  sql: Sql,
  run: RunSummary,
  now: number,
): Promise<{ flushed: number; kvWrites: number; ok: boolean }> {
  const merged: Pending = { incidents: [], quarantine: [] };
  const nonEmpty: number[] = [];
  for (let shard = 0; shard < SHARDS; shard++) {
    const raw = await kv.get(pendingKey(shard));
    if (!raw) continue;
    const pending = JSON.parse(raw) as Pending;
    if (pending.incidents.length + pending.quarantine.length === 0) continue;
    merged.incidents.push(...pending.incidents);
    merged.quarantine.push(...pending.quarantine);
    nonEmpty.push(shard);
  }
  try {
    await sql(statements(merged, run, now));
  } catch (error) {
    // Kept in the queue and retried, but never silent: the run itself is failed by the caller.
    console.error(JSON.stringify({ flushFailed: true, error: String(error).slice(0, 300) }));
    return { flushed: 0, kvWrites: 0, ok: false };
  }
  for (const shard of nonEmpty) await kv.put(pendingKey(shard), JSON.stringify(EMPTY));
  return { flushed: merged.incidents.length, kvWrites: nonEmpty.length, ok: true };
}
