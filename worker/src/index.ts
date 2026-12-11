// Cloudflare Worker entry: the every-minute cron runs one shard; /v1/* serves the edge API.
import { neon } from "@neondatabase/serverless";
import { type Deps, type KV, type Service, runShard, stateKey, type State } from "./collect";
import { addPending, flush, SHARDS, type Sql } from "./flush";
import services from "./services.json";
import { liveAnswer } from "./upstream";

export interface Env {
  KV: KVNamespace;
  NEON_COLLECTOR_URL: string;
  USER_AGENT: string;
}

const SWEEP_KEY = "sweep";
const STALE_AFTER_MIN = 90;
const TIMEOUT_MS = 5_000;

/** FNV-1a: a stable shard for every service slug. */
export function shardOf(slug: string): number {
  let hash = 0x811c9dc5;
  for (const byte of new TextEncoder().encode(slug)) {
    hash = Math.imul(hash ^ byte, 0x01000193) >>> 0;
  }
  return hash % SHARDS;
}

export const shardServices = (shard: number): Service[] =>
  services.filter((s) => shardOf(s.slug) === shard).map((s) => ({ slug: s.slug, url: s.url }));

export const shardForMinute = (scheduledTime: number): number =>
  new Date(scheduledTime).getUTCMinutes() % SHARDS;

function depsFor(env: Env): Deps {
  return {
    now: () => Date.now(),
    kv: env.KV as unknown as KV,
    fetch: async (url, headers) => {
      const reply = await fetch(url, {
        headers: { ...headers, "User-Agent": env.USER_AGENT },
        signal: AbortSignal.timeout(TIMEOUT_MS),
      });
      return { status: reply.status, etag: reply.headers.get("ETag"), text: () => reply.text() };
    },
  };
}

function neonSql(env: Env): Sql {
  const sql = neon(env.NEON_COLLECTOR_URL);
  return async (statements) => {
    await sql.transaction(statements.map((s) => sql.query(s.text, s.params)));
  };
}

export async function scheduled(event: { scheduledTime: number }, env: Env): Promise<void> {
  const shard = shardForMinute(event.scheduledTime);
  const deps = depsFor(env);
  const started = Date.now();
  const result = await runShard(shard, shardServices(shard), deps);
  let kvWrites = result.kvWrites + (await addPending(deps.kv, shard, result.changed, result.quarantine));
  let flushed = null;
  if (shard === 0) {
    flushed = await flush(
      deps.kv,
      neonSql(env),
      {
        shard,
        startedAt: started,
        hostsOk: result.hostsOk,
        hostsFailed: result.hostsFailed,
        hostsSkippedBreaker: result.hostsSkippedBreaker,
      },
      Date.now(),
    );
    kvWrites += flushed.kvWrites;
  }
  if (shard === SHARDS - 1) {
    await env.KV.put(SWEEP_KEY, String(Date.now())); // end of a full sweep: the freshness mark
    kvWrites++;
  }
  console.log(JSON.stringify({ shard, ...result, changed: result.changed.length, quarantine: result.quarantine.length, flushed, kvWrites }));
  // A flush that Neon rejected must show as a failed run, not a green one (PLAN 11.5 SLO).
  if (flushed && !flushed.ok) throw new Error("flush to Neon failed");
}

const JSON_HEADERS = {
  "content-type": "application/json",
  "cache-control": "public, s-maxage=60, stale-while-revalidate=300",
  "access-control-allow-origin": "*",
};
const reply = (body: unknown, status = 200): Response =>
  new Response(JSON.stringify({ schemaVersion: 1, ...(body as object) }), {
    status,
    headers: JSON_HEADERS,
  });

const RELEASE_KEY = "release";
const RELEASE_DOWNLOAD = "https://github.com/iamnikhil-adev/fault-lines/releases/latest/download/";
const ASSETS: Record<string, string> = {
  "/v1/search-index": "search-index.json",
  "/v1/slo": "slo.json",
};

/** Cached in KV for an hour so page polls do not keep Neon's compute awake. */
async function latestRelease(env: Env): Promise<object | null> {
  const cached = await env.KV.get(RELEASE_KEY);
  if (cached) return JSON.parse(cached) as object;
  try {
    const rows = await neon(env.NEON_COLLECTOR_URL).query(
      'select release_id as id, data_cutoff as "dataCutoff" from release order by created_at desc limit 1',
    );
    const release = (rows as object[])[0] ?? null;
    if (release) await env.KV.put(RELEASE_KEY, JSON.stringify(release), { expirationTtl: 3600 });
    return release;
  } catch (error) {
    console.error("release lookup failed", error);
    return null; // freshness must answer even when Neon does not
  }
}

export async function handle(request: Request, env: Env): Promise<Response> {
  const { pathname } = new URL(request.url);
  if (request.method !== "GET") return reply({ error: "method not allowed" }, 405);
  if (pathname === "/v1/freshness") {
    const sweep = Number((await env.KV.get(SWEEP_KEY)) ?? 0);
    const ageMinutes = sweep ? Math.round((Date.now() - sweep) / 60_000) : null;
    return reply({
      lastSweepAt: sweep ? new Date(sweep).toISOString() : null,
      ageMinutes,
      stale: ageMinutes === null || ageMinutes > STALE_AFTER_MIN,
      release: await latestRelease(env),
    });
  }
  if (pathname === "/v1/open-incidents") {
    const open = [];
    for (let shard = 0; shard < SHARDS; shard++) {
      const raw = await env.KV.get(stateKey(shard));
      if (!raw) continue;
      for (const [service, host] of Object.entries((JSON.parse(raw) as State).hosts)) {
        for (const [id, incident] of Object.entries(host.open)) open.push({ service, id, ...incident });
      }
    }
    return reply({ incidents: open });
  }
  if (pathname === "/v1/upstream-now") {
    const answer = await liveAnswer();
    return answer ? reply(answer) : reply({ error: "live feed unavailable" }, 503);
  }
  const asset = ASSETS[pathname];
  if (asset) {
    // the daily release assets, re-served because GitHub sends no CORS header
    const file = await fetch(RELEASE_DOWNLOAD + asset);
    if (!file.ok) return reply({ error: "not published yet" }, 503);
    return new Response(file.body, {
      headers: { ...JSON_HEADERS, "cache-control": "public, max-age=3600" },
    });
  }
  return reply({ error: "not found" }, 404);
}

export default {
  scheduled: (event: { scheduledTime: number }, env: Env) => scheduled(event, env),
  fetch: (request: Request, env: Env) => handle(request, env),
};
