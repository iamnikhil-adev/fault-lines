// "Is it upstream now?" (PLAN 9): open upstream incidents x the frozen dependency edges. The open
// incidents come from the Appwrite collector's public row; the Worker's own cron is stopped.
import map from "./edges.json";

const ROW = "https://sgp.cloud.appwrite.io/v1/tablesdb/ops/tables/site/rows/now";
const PROJECT = "6b103397001d02998dfe"; // public identifier, also in web/app/live.tsx
const STALE_AFTER_MIN = 150; // an hourly collector, with room for one missed run

export type Open = { service: string; id: string; title: string; impact: string; created_at: string };
export type Edge = { upstream: string; downstream: string; hits: number; of: number };

export function upstreamNow(open: Open[], edges: Edge[] = map.edges) {
  const broken = new Set(open.map((i) => i.service));
  return open.flatMap((incident) => {
    const alsoSeen = edges
      .filter((e) => e.upstream === incident.service)
      .map((e) => ({ service: e.downstream, hits: e.hits, of: e.of, openNow: broken.has(e.downstream) }));
    return alsoSeen.length ? [{ ...incident, alsoSeen }] : [];
  });
}

/** null when the feed is unreachable, unreadable or out of date: no answer beats a stale one. */
export async function liveAnswer(get: typeof fetch = fetch) {
  try {
    const response = await get(ROW, {
      headers: { "X-Appwrite-Project": PROJECT },
      signal: AbortSignal.timeout(5_000),
    });
    if (!response.ok) return null;
    const row = (await response.json()) as { ran_at: string; open_json: string };
    if (!(Date.now() - Date.parse(row.ran_at) <= STALE_AFTER_MIN * 60_000)) return null;
    return {
      feedAt: row.ran_at,
      mapRelease: map.release,
      windowMin: map.windowMin,
      exploratory: true, // the pooled signal test (G3) failed
      incidents: upstreamNow(JSON.parse(row.open_json) as Open[]),
    };
  } catch (error) {
    console.error("upstream-now feed failed", error);
    return null;
  }
}
