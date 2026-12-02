// One shard of the live collector (PLAN 5, 7, 11.2): conditional fetches, change detection,
// circuit breaker, a subrequest budget, and KV writes only when something changed.
import { type Incident, type Quarantined, statuspage } from "./normalise";

export interface KV {
  get(key: string): Promise<string | null>;
  put(key: string, value: string): Promise<void>;
}
export type Reply = { status: number; etag: string | null; text(): Promise<string> };
export type Fetch = (url: string, headers: Record<string, string>) => Promise<Reply>;
export type Deps = { fetch: Fetch; kv: KV; now: () => number };
export type Service = { slug: string; url: string };

export const SUBREQUEST_BUDGET = 45; // Workers Free allows 50 external subrequests per run
export const BREAKER_FAILURES = 3;
export const BREAKER_MS = 2 * 60 * 60_000;

type Host = {
  etag?: string;
  failures: number;
  openUntil: number; // breaker: no requests before this time; the first one after is a probe
  seen: Record<string, string>; // incident code -> fingerprint of its history entry
  open: Record<string, OpenIncident>; // unresolved incidents, served by /v1/open-incidents
};
export type OpenIncident = { title: string; impact: string; created_at: string };
export type State = { hosts: Record<string, Host> };
export type Listed = {
  code: string;
  name: string;
  message: string;
  impact: string;
  timestamp: string;
  month: number; // 0 = the newest month on the page
};

export type ShardResult = {
  changed: Incident[];
  quarantine: Quarantined[];
  hostsOk: number;
  hostsFailed: number;
  hostsSkippedBreaker: number;
  notModified: number;
  deferred: number;
  kvWrites: number;
  subrequests: number;
};

export const stateKey = (shard: number): string => `state:${shard}`;

async function fingerprint(entry: Listed): Promise<string> {
  const text = `${entry.impact}|${entry.timestamp}|${entry.message}`;
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return Array.from(new Uint8Array(digest).slice(0, 8), (b) => b.toString(16).padStart(2, "0")).join(
    "",
  );
}

const same = (a: Host, b: Host): boolean => JSON.stringify(a) === JSON.stringify(b);

/** Incidents listed on the first history page, leaving out scheduled maintenance. */
export function listIncidents(text: string): Listed[] {
  const months = (JSON.parse(text) as { months?: { incidents?: Listed[] }[] }).months;
  if (!Array.isArray(months)) throw new Error("no months in history.json");
  return months
    .flatMap((month, index) => (month.incidents ?? []).map((entry) => ({ ...entry, month: index })))
    .filter((entry) => /^[A-Za-z0-9]+$/.test(String(entry.code)) && entry.impact !== "maintenance");
}

export async function runShard(shard: number, services: Service[], deps: Deps): Promise<ShardResult> {
  const result: ShardResult = {
    changed: [],
    quarantine: [],
    hostsOk: 0,
    hostsFailed: 0,
    hostsSkippedBreaker: 0,
    notModified: 0,
    deferred: 0,
    kvWrites: 0,
    subrequests: 0,
  };
  const before = await deps.kv.get(stateKey(shard));
  const state: State = before ? (JSON.parse(before) as State) : { hosts: {} };
  const originals = structuredClone(state);
  const own = new Set(services.map((s) => s.slug));
  for (const slug of Object.keys(state.hosts)) if (!own.has(slug)) delete state.hosts[slug]; // moved by a shard change

  for (const service of services) {
    const host = (state.hosts[service.slug] ??= { failures: 0, openUntil: 0, seen: {}, open: {} });
    if (deps.now() < host.openUntil) {
      result.hostsSkippedBreaker++;
      continue;
    }
    if (result.subrequests >= SUBREQUEST_BUDGET) {
      result.deferred++;
      continue;
    }
    try {
      result.subrequests++;
      const headers: Record<string, string> = host.etag ? { "If-None-Match": host.etag } : {};
      const reply = await deps.fetch(`${service.url}/history.json?page=1`, headers);
      if (reply.status === 304) {
        result.notModified++;
        result.hostsOk++;
        host.failures = 0;
        continue;
      }
      if (reply.status !== 200) throw new Error(`HTTP ${reply.status}`);
      const listed = listIncidents(await reply.text());
      const prints = new Map<string, string>();
      for (const entry of listed) prints.set(entry.code, await fingerprint(entry));
      // First sight of a host: older months are history, which the Neon seed and the VM backfill
      // supply, so they are marked seen without fetching. Only the newest month is fetched.
      const firstSight = Object.keys(host.seen).length === 0 && host.etag === undefined;
      if (firstSight) {
        for (const entry of listed) if (entry.month > 0) host.seen[entry.code] = prints.get(entry.code)!;
      }
      const todo = listed.filter((entry) => host.seen[entry.code] !== prints.get(entry.code));
      let deferred = 0;
      for (const entry of todo) {
        if (result.subrequests >= SUBREQUEST_BUDGET) {
          deferred++;
          continue;
        }
        result.subrequests++;
        const detail = await deps.fetch(`${service.url}/incidents/${entry.code}.json`, {});
        if (detail.status !== 200) {
          deferred++; // try again next run; the host itself answered, so it is not a failure
          continue;
        }
        const normalised = await statuspage(service.slug, [JSON.parse(await detail.text())]);
        result.changed.push(...normalised.incidents);
        for (const item of normalised.incidents) {
          if (item.resolved_at === null) {
            host.open[item.external_id] = {
              title: item.title,
              impact: item.impact,
              created_at: item.created_at,
            };
          } else {
            delete host.open[item.external_id];
          }
        }
        result.quarantine.push(...normalised.quarantine);
        host.seen[entry.code] = prints.get(entry.code)!;
      }
      result.deferred += deferred;
      // keep the old ETag while work is deferred, so the next run looks at the page again
      if (deferred === 0) host.etag = reply.etag ?? undefined;
      host.failures = 0;
      result.hostsOk++;
    } catch {
      result.hostsFailed++;
      host.failures++;
      if (host.failures >= BREAKER_FAILURES) {
        host.openUntil = deps.now() + BREAKER_MS;
        host.failures = 0; // after the pause, one probe; three more failures reopen it
      }
    }
  }

  const changedState =
    Object.keys(originals.hosts).length !== Object.keys(state.hosts).length ||
    Object.keys(state.hosts).some(
      (slug) => !originals.hosts[slug] || !same(originals.hosts[slug]!, state.hosts[slug]!),
    );
  if (changedState) {
    await deps.kv.put(stateKey(shard), JSON.stringify(state));
    result.kvWrites++;
  }
  return result;
}
