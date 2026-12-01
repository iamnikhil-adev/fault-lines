// Source payloads -> canonical incidents. Mirrors collector/normalise.py: both must produce
// byte-identical canonical JSON for collector/fixtures (see test/golden.test.ts).
import { z } from "zod";

export type Update = {
  external_id: string;
  status: string;
  body: string;
  created_at: string;
  content_hash: string;
  uid: string;
};
export type Incident = {
  service: string;
  external_id: string;
  title: string;
  impact_raw: string;
  impact: string;
  created_at: string;
  resolved_at: string | null;
  backfilled: boolean;
  components: string[];
  content_hash: string;
  uid: string;
  updates: Update[];
};
export type Quarantined = { source: string; service_slug: string; reason: string; payload: string };
export type Result = { incidents: Incident[]; quarantine: Quarantined[] };

const NAMESPACE_URL = "6ba7b811-9dad-11d1-80b4-00c04fd430c8";
const NAMESPACE_NAME = "https://github.com/fault-lines";
const LATE_POST_MS = 5 * 60_000;
const encoder = new TextEncoder();

// --- canonical form ----------------------------------------------------------

/** Order by Unicode code point (Python's string order), not by UTF-16 unit. */
export function byCodePoint(a: string, b: string): number {
  const x = Array.from(a);
  const y = Array.from(b);
  for (let i = 0; i < Math.min(x.length, y.length); i++) {
    const difference = x[i]!.codePointAt(0)! - y[i]!.codePointAt(0)!;
    if (difference !== 0) return difference;
  }
  return x.length - y.length;
}

export function canonicalJson(value: unknown): string {
  if (Array.isArray(value)) return `[${value.map(canonicalJson).join(",")}]`;
  if (value !== null && typeof value === "object") {
    const record = value as Record<string, unknown>;
    const fields = Object.keys(record)
      .sort(byCodePoint)
      .map((key) => `${JSON.stringify(key)}:${canonicalJson(record[key])}`);
    return `{${fields.join(",")}}`;
  }
  return JSON.stringify(value);
}

const hex = (bytes: Uint8Array): string =>
  Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");

export async function contentHash(value: unknown): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", encoder.encode(canonicalJson(value)));
  return hex(new Uint8Array(digest));
}

async function uuid5(namespace: string, name: string): Promise<string> {
  const prefix = namespace.replaceAll("-", "").match(/../g)!.map((h) => parseInt(h, 16));
  const data = new Uint8Array([...prefix, ...encoder.encode(name)]);
  const bytes = new Uint8Array(await crypto.subtle.digest("SHA-1", data)).slice(0, 16);
  bytes[6] = (bytes[6]! & 0x0f) | 0x50;
  bytes[8] = (bytes[8]! & 0x3f) | 0x80;
  return hex(bytes).replace(/^(.{8})(.{4})(.{4})(.{4})/, "$1-$2-$3-$4-");
}

let namespace: Promise<string> | undefined;
async function uid(...parts: string[]): Promise<string> {
  namespace ??= uuid5(NAMESPACE_URL, NAMESPACE_NAME);
  return uuid5(await namespace, parts.join(":"));
}

export const clean = (text: string): string =>
  text
    .replaceAll("\r\n", "\n")
    .replaceAll("\u0000", "")
    .replace(/\p{Surrogate}/gu, "�");

// --- inbound shapes (validation at the boundary) -----------------------------

const ISO =
  /^(\d{4})-(\d\d)-(\d\d)[T ](\d\d):(\d\d):(\d\d)(?:\.(\d+))?(?:Z|([+-])(\d\d):?(\d\d))$/;

/** A zoned timestamp as epoch milliseconds (finer digits are dropped), or null. */
export function parseTime(text: string): number | null {
  const m = ISO.exec(text);
  if (!m) return null;
  const [year, month, day, hour, minute, second] = m.slice(1, 7).map(Number);
  const millis = Number((m[7] ?? "").padEnd(3, "0").slice(0, 3));
  const date = new Date(0);
  date.setUTCFullYear(year!, month! - 1, day!);
  date.setUTCHours(hour!, minute!, second!, millis);
  const real =
    date.getUTCFullYear() === year &&
    date.getUTCMonth() === month! - 1 &&
    date.getUTCDate() === day &&
    date.getUTCHours() === hour &&
    date.getUTCMinutes() === minute &&
    date.getUTCSeconds() === second;
  const offsetHours = Number(m[9] ?? 0);
  const offsetMinutes = Number(m[10] ?? 0);
  if (!real || year === 0 || offsetHours > 23 || offsetMinutes > 59) return null;
  const sign = m[8] === "-" ? -1 : 1;
  return date.getTime() - sign * (offsetHours * 60 + offsetMinutes) * 60_000;
}

const time = z.string().transform((text, context) => {
  const value = parseTime(text);
  if (value === null) {
    context.addIssue({ code: z.ZodIssueCode.custom, message: "not a zoned timestamp" });
    return z.NEVER;
  }
  return value;
});
const integer = z.union([
  z.number().int(),
  z.string().regex(/^-?\d+$/).transform(Number),
]);

const SpIncident = z.object({
  id: z.string(),
  name: z.string(),
  impact: z.string(),
  created_at: time,
  resolved_at: time.nullish(),
  scheduled_for: time.nullish(),
  incident_updates: z.array(
    z.object({
      id: z.string(),
      status: z.string(),
      body: z.string().nullish(),
      created_at: time,
      affected_components: z
        .union([z.array(z.object({ name: z.string() })), z.record(z.string())])
        .nullish(),
    }),
  ),
});

const GcpIncident = z.object({
  id: z.string(),
  begin: time,
  created: time,
  end: time.nullish(),
  external_desc: z.string(),
  severity: z.string(),
  status_impact: z.string(),
  updates: z.array(
    z.object({ when: time, created: time, text: z.string(), status: z.string() }),
  ),
});

const AwsEvent = z.object({
  arn: z.string(),
  summary: z.string(),
  status: integer,
  date: integer,
  event_log: z.array(z.object({ message: z.string(), status: integer, timestamp: integer })),
});

// --- adapters ----------------------------------------------------------------

const MAX_MS = Date.UTC(9999, 11, 31, 23, 59, 59, 999);
const iso = (ms: number): string => new Date(ms).toISOString();

type Draft = { external_id: string; status: string; body: string; at: number };

async function build(
  service: string,
  externalId: string,
  title: string,
  impactRaw: string,
  impact: string,
  createdAt: number,
  resolvedAt: number | null,
  drafts: Draft[],
  firstComponents?: (updateId: string) => string[],
): Promise<Incident> {
  const ordered = [...drafts].sort(
    (a, b) => a.at - b.at || byCodePoint(a.external_id, b.external_id),
  );
  const updates: Update[] = [];
  for (const draft of ordered) {
    const row = {
      external_id: clean(draft.external_id),
      status: clean(draft.status),
      body: clean(draft.body),
      created_at: iso(draft.at),
    };
    updates.push({
      ...row,
      content_hash: await contentHash(row),
      uid: await uid("update", service, externalId, draft.external_id),
    });
  }
  const first = ordered[0];
  const components =
    firstComponents && first
      ? [...new Set(firstComponents(first.external_id).map(clean))].sort(byCodePoint)
      : [];
  const row = {
    service,
    external_id: clean(externalId),
    title: clean(title),
    impact_raw: clean(impactRaw),
    impact,
    created_at: iso(createdAt),
    resolved_at: resolvedAt === null ? null : iso(resolvedAt),
    // PLAN 3.4: no platform flag, so late-posted = first update after, or <=5 min before, end
    backfilled: resolvedAt !== null && (first?.at ?? createdAt) >= resolvedAt - LATE_POST_MS,
    components,
  };
  return {
    ...row,
    content_hash: await contentHash(row),
    uid: await uid("incident", service, externalId),
    updates,
  };
}

type Adapter = (service: string, payloads: unknown[]) => Promise<Result>;

/** Run `one` per payload; a string outcome is the quarantine reason, null means skip. */
function adapter<S extends z.ZodTypeAny>(
  source: string,
  schema: S,
  one: (service: string, raw: z.output<S>) => Promise<Incident | string | null>,
): Adapter {
  return async (service, payloads) => {
    const result: Result = { incidents: [], quarantine: [] };
    for (const payload of payloads) {
      const parsed = schema.safeParse(payload);
      const outcome = parsed.success ? await one(service, parsed.data) : parsed.error.message;
      if (typeof outcome === "string") {
        result.quarantine.push({
          source,
          service_slug: service,
          reason: outcome.slice(0, 500),
          payload: clean(canonicalJson(payload ?? null)).slice(0, 100_000),
        });
      } else if (outcome) {
        result.incidents.push(outcome);
      }
    }
    return result;
  };
}

const SEVERITIES = ["none", "minor", "major", "critical"];

const NO_COMPONENT = "No components were affected by this update.";

/** Old records give [{name}], some give {component id: name}; a placeholder sentence means none. */
function componentNames(listed: { name: string }[] | Record<string, string> | null | undefined): string[] {
  const names = Array.isArray(listed) ? listed.map((c) => c.name) : Object.values(listed ?? {});
  return names.filter((name) => name !== NO_COMPONENT);
}

export const statuspage = adapter("statuspage", SpIncident, async (service, raw) => {
  if (raw.scheduled_for != null || raw.impact === "maintenance") return null;
  if (!SEVERITIES.includes(raw.impact)) return `impact ${raw.impact}`;
  const components = new Map(raw.incident_updates.map((u) => [u.id, componentNames(u.affected_components)]));
  return build(
    service,
    raw.id,
    raw.name,
    raw.impact,
    raw.impact,
    raw.created_at,
    raw.resolved_at ?? null,
    raw.incident_updates.map((u) => ({
      external_id: u.id,
      status: u.status,
      body: u.body ?? "",
      at: u.created_at,
    })),
    (id) => components.get(id) ?? [],
  );
});

const GCP_IMPACT: Record<string, string> = { low: "minor", medium: "major", high: "critical" };

export const gcp = adapter("gcp", GcpIncident, async (service, raw) => {
  if (!Object.hasOwn(GCP_IMPACT, raw.severity)) return `severity ${raw.severity}`;
  return build(
    service,
    raw.id,
    raw.external_desc,
    `${raw.severity}/${raw.status_impact}`,
    GCP_IMPACT[raw.severity]!,
    raw.created,
    raw.end ?? null,
    raw.updates.map((u) => ({
      external_id: iso(u.created),
      status: u.status,
      body: u.text,
      at: u.when,
    })),
  );
});

export const aws = adapter("aws", AwsEvent, async (service, raw) => {
  const codes = [raw.status, ...raw.event_log.map((log) => log.status)];
  const seconds = [raw.date, ...raw.event_log.map((log) => log.timestamp)];
  if (!raw.event_log.length || !codes.every((c) => c >= 0 && c < SEVERITIES.length)) {
    return "empty event log or unknown status code";
  }
  if (!seconds.every((s) => s >= 0 && s * 1000 <= MAX_MS)) return "time out of range";
  const logs = [...raw.event_log].sort((a, b) => a.timestamp - b.timestamp);
  const resolved = raw.summary.startsWith("[RESOLVED]");
  const highest = Math.max(...codes);
  return build(
    service,
    raw.arn,
    raw.summary.replace(/^\[RESOLVED\]/, "").trim(),
    String(highest),
    SEVERITIES[highest]!,
    raw.date * 1000,
    resolved ? logs[logs.length - 1]!.timestamp * 1000 : null,
    logs.map((log) => ({
      external_id: String(log.timestamp),
      status: String(log.status),
      body: log.message,
      at: log.timestamp * 1000,
    })),
  );
});

export const ADAPTERS: Record<string, Adapter> = { statuspage, gcp, aws };
