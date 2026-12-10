import { expect, test } from "vitest";
import services from "../src/services.json";
import { SHARDS } from "../src/flush";
import { handle, shardForMinute, shardOf, shardServices, type Env } from "../src/index";

function env(entries: Record<string, string> = {}): Env {
  const store = new Map(Object.entries(entries));
  return {
    KV: { get: async (k: string) => store.get(k) ?? null, put: async () => {} } as unknown as KVNamespace,
    NEON_COLLECTOR_URL: "",
    USER_AGENT: "test",
  };
}

test("every service is in exactly one shard and shards stay within the request budget", () => {
  const sizes = Array.from({ length: SHARDS }, (_, shard) => shardServices(shard).length);
  expect(sizes.reduce((a, b) => a + b, 0)).toBe(services.length);
  expect(Math.max(...sizes)).toBeLessThanOrEqual(16); // G10: about 10 hosts per run, never a long tail
  expect(shardOf("github")).toBe(shardOf("github"));
});

test("the cron minute picks the shard, cycling every 30 minutes", () => {
  const at = (minute: number): number => Date.UTC(2026, 11, 1, 10, minute);
  expect([0, 1, 29, 30, 59].map((m) => shardForMinute(at(m)))).toEqual([0, 1, 29, 0, 29]);
});

test("freshness reports age and flags stale data; no sweep yet counts as stale", async () => {
  const fresh = await handle(
    new Request("https://x.test/v1/freshness"),
    env({ sweep: String(Date.now() - 10 * 60_000) }),
  );
  expect(await fresh.json()).toMatchObject({ schemaVersion: 1, ageMinutes: 10, stale: false });
  expect(fresh.headers.get("cache-control")).toContain("s-maxage=60");
  const never = await (await handle(new Request("https://x.test/v1/freshness"), env())).json();
  expect(never).toMatchObject({ stale: true, ageMinutes: null });
  const old = await handle(
    new Request("https://x.test/v1/freshness"),
    env({ sweep: String(Date.now() - 200 * 60_000) }),
  );
  expect(await old.json()).toMatchObject({ stale: true });
});

test("freshness carries the cached release, and null when Neon cannot be reached", async () => {
  const release = { id: "sync-1", dataCutoff: "2026-12-10T00:00:00Z" };
  const cached = await handle(new Request("https://x.test/v1/freshness"), env({ release: JSON.stringify(release) }));
  expect(await cached.json()).toMatchObject({ release });
  const none = await handle(new Request("https://x.test/v1/freshness"), env());
  expect(await none.json()).toMatchObject({ release: null });
});

test("open incidents come from the shard state; other paths and methods are refused", async () => {
  const state = JSON.stringify({
    hosts: {
      a: { failures: 0, openUntil: 0, seen: {}, open: { i1: { title: "T", impact: "major", created_at: "c" } } },
    },
  });
  const response = await handle(new Request("https://x.test/v1/open-incidents"), env({ "state:2": state }));
  expect(await response.json()).toEqual({
    schemaVersion: 1,
    incidents: [{ service: "a", id: "i1", title: "T", impact: "major", created_at: "c" }],
  });
  expect((await handle(new Request("https://x.test/other"), env())).status).toBe(404);
  expect((await handle(new Request("https://x.test/v1/freshness", { method: "POST" }), env())).status).toBe(405);
});
