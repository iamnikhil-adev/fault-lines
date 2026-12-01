import { expect, test } from "vitest";
import type { KV } from "../src/collect";
import { addPending, flush, type Statement } from "../src/flush";
import { statuspage } from "../src/normalise";

const payload = (id: string, name: string): unknown => ({
  id,
  name,
  impact: "minor",
  created_at: "2026-12-01T10:00:00Z",
  resolved_at: null,
  incident_updates: [
    {
      id: `${id}u`,
      status: "investigating",
      body: "b",
      created_at: "2026-12-01T10:01:00Z",
      affected_components: [{ name: "API" }],
    },
  ],
});

function memory(): { kv: KV; puts: () => number; store: Map<string, string> } {
  const store = new Map<string, string>();
  let puts = 0;
  return {
    store,
    puts: () => puts,
    kv: {
      get: async (k) => store.get(k) ?? null,
      put: async (k, v) => {
        puts++;
        store.set(k, v);
      },
    },
  };
}
const run = { shard: 0, startedAt: 0, hostsOk: 25, hostsFailed: 0, hostsSkippedBreaker: 0 };

test("nothing queued means no KV write; a newer copy of an incident replaces the old one", async () => {
  const m = memory();
  expect(await addPending(m.kv, 3, [], [])).toBe(0);
  expect(m.puts()).toBe(0);
  const first = (await statuspage("s", [payload("a", "one")])).incidents;
  const second = (await statuspage("s", [payload("a", "two")])).incidents;
  await addPending(m.kv, 3, first, []);
  await addPending(m.kv, 3, second, []);
  const queued = JSON.parse(m.store.get("pending:3")!);
  expect(queued.incidents).toHaveLength(1);
  expect(queued.incidents[0].title).toBe("two");
});

test("flush sends every shard's rows in one transaction, then empties only those queues", async () => {
  const m = memory();
  await addPending(m.kv, 1, (await statuspage("s", [payload("a", "A")])).incidents, []);
  await addPending(m.kv, 7, (await statuspage("t", [payload("b", "B")])).incidents, []);
  const sent: Statement[][] = [];
  const result = await flush(m.kv, async (s) => void sent.push(s), run, 1_000);
  expect(result).toEqual({ flushed: 2, kvWrites: 2, ok: true });
  expect(sent).toHaveLength(1);
  const kinds = sent[0]!.map((s) => s.text.trim().split(/\s+/).slice(0, 3).join(" "));
  expect(kinds.filter((k) => k === "insert into incident")).toHaveLength(2);
  expect(kinds.filter((k) => k === "insert into incident_update")).toHaveLength(2);
  expect(kinds.at(-1)).toBe("insert into ingest_run");
  expect(JSON.parse(m.store.get("pending:1")!).incidents).toEqual([]);
  expect(m.store.has("pending:2")).toBe(false);
});

test("a quiet half hour still writes the heartbeat row, and a failed flush keeps the queue", async () => {
  const m = memory();
  const sent: Statement[][] = [];
  await flush(m.kv, async (s) => void sent.push(s), run, 1_000);
  expect(sent[0]).toHaveLength(1);
  expect(m.puts()).toBe(0);

  await addPending(m.kv, 2, (await statuspage("s", [payload("a", "A")])).incidents, []);
  const failed = await flush(
    m.kv,
    async () => {
      throw new Error("neon asleep");
    },
    run,
    2_000,
  );
  expect(failed.ok).toBe(false);
  expect(JSON.parse(m.store.get("pending:2")!).incidents).toHaveLength(1);
});
