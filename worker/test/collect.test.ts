import { describe, expect, test } from "vitest";
import {
  BREAKER_FAILURES,
  BREAKER_MS,
  SUBREQUEST_BUDGET,
  type Deps,
  type Reply,
  runShard,
} from "../src/collect";

const history = (...entries: [string, string][]): string =>
  JSON.stringify({
    months: [
      {
        incidents: entries.map(([code, message]) => ({
          code,
          name: code,
          message,
          impact: "minor",
          timestamp: "t",
        })),
      },
    ],
  });
const incident = (id: string): string =>
  JSON.stringify({
    id,
    name: `incident ${id}`,
    impact: "minor",
    created_at: "2026-12-01T10:00:00Z",
    resolved_at: null,
    incident_updates: [
      { id: `${id}u`, status: "investigating", body: "b", created_at: "2026-12-01T10:01:00Z" },
    ],
  });
const ok = (body: string, etag: string | null = '"v1"'): Reply => ({
  status: 200,
  etag,
  text: async () => body,
});
const status = (code: number): Reply => ({ status: code, etag: null, text: async () => "" });

function world(routes: Record<string, () => Reply>) {
  const calls: { url: string; headers: Record<string, string> }[] = [];
  const store = new Map<string, string>();
  let now = 1_000_000;
  let puts = 0;
  const deps: Deps = {
    fetch: async (url, headers) => {
      calls.push({ url, headers });
      const route = routes[url];
      if (!route) throw new Error("network");
      return route();
    },
    kv: {
      get: async (key) => store.get(key) ?? null,
      put: async (key, value) => {
        puts++;
        store.set(key, value);
      },
    },
    now: () => now,
  };
  return { deps, calls, store, advance: (ms: number) => (now += ms), puts: () => puts };
}

const A = { slug: "a", url: "https://a.test" };

describe("runShard", () => {
  test("fetches new incidents once, sends the ETag back, and writes KV only on change", async () => {
    let page = ok(history(["i1", "m"]));
    const w = world({
      "https://a.test/history.json?page=1": () => page,
      "https://a.test/incidents/i1.json": () => ok(incident("i1")),
    });
    const first = await runShard(0, [A], w.deps);
    expect(first.changed.map((i) => i.external_id)).toEqual(["i1"]);
    expect(first.kvWrites).toBe(1);

    page = status(304);
    const second = await runShard(0, [A], w.deps);
    expect(second).toMatchObject({ notModified: 1, kvWrites: 0, changed: [] });
    expect(w.calls.at(-1)!.headers["If-None-Match"]).toBe('"v1"');
    expect(w.puts()).toBe(1);

    page = ok(history(["i1", "m changed"]), '"v2"');
    const third = await runShard(0, [A], w.deps);
    expect(third.changed).toHaveLength(1);
    expect(third.kvWrites).toBe(1);

    page = ok(history(["i1", "m changed"]), '"v2"');
    const fourth = await runShard(0, [A], w.deps); // same content again: no rewrite
    expect(fourth).toMatchObject({ changed: [], kvWrites: 0 });
  });

  test("a failing host opens the breaker after three failures and is skipped for two hours", async () => {
    const w = world({ "https://a.test/history.json?page=1": () => status(500) });
    for (let i = 0; i < BREAKER_FAILURES; i++) await runShard(0, [A], w.deps);
    expect(w.calls).toHaveLength(BREAKER_FAILURES);
    const skipped = await runShard(0, [A], w.deps);
    expect(skipped.hostsSkippedBreaker).toBe(1);
    expect(w.calls).toHaveLength(BREAKER_FAILURES);
    w.advance(BREAKER_MS + 1);
    await runShard(0, [A], w.deps); // the probe
    expect(w.calls).toHaveLength(BREAKER_FAILURES + 1);
  });

  test("one bad host does not stop the others, and garbage is a failure not a crash", async () => {
    const B = { slug: "b", url: "https://b.test" };
    const w = world({
      "https://a.test/history.json?page=1": () => ok("not json"),
      "https://b.test/history.json?page=1": () => ok(history(["x", "m"])),
      "https://b.test/incidents/x.json": () => ok(incident("x")),
    });
    const result = await runShard(0, [A, B], w.deps);
    expect(result).toMatchObject({ hostsFailed: 1, hostsOk: 1 });
    expect(result.changed.map((i) => i.service)).toEqual(["b"]);
  });

  test("stays inside the subrequest budget and finishes the rest next run", async () => {
    const codes = Array.from({ length: 60 }, (_, i) => `c${i}`);
    const routes: Record<string, () => Reply> = {
      "https://a.test/history.json?page=1": () =>
        ok(history(...codes.map((c): [string, string] => [c, "m"]))),
    };
    for (const c of codes) routes[`https://a.test/incidents/${c}.json`] = () => ok(incident(c));
    const w = world(routes);
    const first = await runShard(0, [A], w.deps);
    expect(first.subrequests).toBeLessThanOrEqual(SUBREQUEST_BUDGET);
    expect(first.changed).toHaveLength(SUBREQUEST_BUDGET - 1);
    expect(first.deferred).toBe(60 - (SUBREQUEST_BUDGET - 1));
    const second = await runShard(0, [A], w.deps);
    expect(first.changed.length + second.changed.length).toBe(60);
  });

  test("on first sight only the newest month is fetched; older incidents are marked seen", async () => {
    const page = JSON.stringify({
      months: [
        { incidents: [{ code: "new1", impact: "minor", message: "m", name: "n", timestamp: "t" }] },
        { incidents: [{ code: "old1", impact: "minor", message: "m", name: "n", timestamp: "t" }] },
        { incidents: [{ code: "old2", impact: "minor", message: "m", name: "n", timestamp: "t" }] },
      ],
    });
    const w = world({
      "https://a.test/history.json?page=1": () => ok(page),
      "https://a.test/incidents/new1.json": () => ok(incident("new1")),
    });
    const first = await runShard(0, [A], w.deps);
    expect(first.changed.map((i) => i.external_id)).toEqual(["new1"]);
    expect(first.subrequests).toBe(2);
    expect(Object.keys(JSON.parse(w.store.get("state:0")!).hosts.a.seen).sort()).toEqual([
      "new1",
      "old1",
      "old2",
    ]);
  });

  test("scheduled maintenance and odd codes are never fetched", async () => {
    const w = world({
      "https://a.test/history.json?page=1": () =>
        ok(
          JSON.stringify({
            months: [
              {
                incidents: [
                  { code: "m1", impact: "maintenance", message: "", name: "", timestamp: "" },
                  { code: "../x", impact: "minor", message: "", name: "", timestamp: "" },
                ],
              },
            ],
          }),
        ),
    });
    const result = await runShard(0, [A], w.deps);
    expect(result.subrequests).toBe(1);
  });

  test("drops state for hosts that moved to another shard, and writes the pruned state back", async () => {
    const w = world({
      "https://a.test/history.json?page=1": () => status(304),
    });
    const host = { failures: 0, openUntil: 0, seen: {}, open: {}, etag: '"v1"' };
    w.store.set("state:0", JSON.stringify({ hosts: { a: host, moved: host } }));
    const result = await runShard(0, [A], w.deps);
    expect(result.kvWrites).toBe(1);
    expect(Object.keys(JSON.parse(w.store.get("state:0")!).hosts)).toEqual(["a"]);
  });
});
