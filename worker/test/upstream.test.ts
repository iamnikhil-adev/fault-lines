import { expect, test } from "vitest";
import { liveAnswer, upstreamNow, type Open } from "../src/upstream";

const open = (service: string): Open => ({
  service,
  id: "i",
  title: "t",
  impact: "minor",
  created_at: "2026-12-11T00:00:00Z",
});
const edges = [{ upstream: "up", downstream: "down", hits: 3, of: 10 }];
const feed = (ranAt: Date, status = 200) =>
  (async () =>
    new Response(JSON.stringify({ ran_at: ranAt.toISOString(), open_json: "[]" }), {
      status,
    })) as typeof fetch;

test("only upstreams with edges are listed, and say whether the other side is broken", () => {
  expect(upstreamNow([open("other")], edges)).toEqual([]);
  expect(upstreamNow([open("up")], edges)[0]!.alsoSeen).toEqual([
    { service: "down", hits: 3, of: 10, openNow: false },
  ]);
  expect(upstreamNow([open("up"), open("down")], edges)[0]!.alsoSeen[0]!.openNow).toBe(true);
});

test("a stale or failing feed gives no answer", async () => {
  expect(await liveAnswer(feed(new Date()))).toMatchObject({ incidents: [], exploratory: true });
  expect(await liveAnswer(feed(new Date(Date.now() - 200 * 60_000)))).toBeNull();
  expect(await liveAnswer(feed(new Date(), 500))).toBeNull();
});
