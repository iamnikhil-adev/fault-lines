"use client";

import { type CSSProperties, useEffect, useState } from "react";
import { bySlug } from "./services-data";

export const API = process.env.NEXT_PUBLIC_API_URL ?? "";

export type Freshness = { lastSweepAt: string | null; ageMinutes: number | null; stale: boolean };
export type Open = { service: string; id: string; title: string; impact: string; created_at: string };
export type Sev = "critical" | "major" | "minor" | "none";

export const ORDER: Sev[] = ["critical", "major", "minor", "none"];
export const LABEL: Record<Sev, string> = {
  critical: "Critical",
  major: "Major",
  minor: "Minor",
  none: "Notice",
};
const IDENTITY = ["var(--id-1)", "var(--id-2)", "var(--id-3)", "var(--id-4)"];

async function get<T>(path: string): Promise<T> {
  const reply = await fetch(`${API}${path}`);
  if (!reply.ok) throw new Error(`${path}: HTTP ${reply.status}`);
  return (await reply.json()) as T;
}

export const sevOf = (impact: string): Sev =>
  ORDER.includes(impact as Sev) ? (impact as Sev) : "none";

/** A stable hue per service name: colour follows the entity, never its rank. */
export function hueOf(slug: string): string {
  let hash = 0;
  for (const ch of slug) hash = (hash * 31 + ch.charCodeAt(0)) >>> 0;
  return IDENTITY[hash % IDENTITY.length]!;
}

export const nameOf = (slug: string): string =>
  bySlug[slug]?.name ??
  slug
    .split("-")
    .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
    .join(" ");

export const initials = (name: string): string =>
  name
    .split(/[\s-]+/)
    .map((w) => w.charAt(0))
    .join("")
    .slice(0, 2)
    .toUpperCase();

export function openFor(createdAt: string, now: number): string {
  const minutes = Math.max(0, Math.round((now - Date.parse(createdAt)) / 60_000));
  if (minutes < 60) return `${minutes} min`;
  const hours = Math.floor(minutes / 60);
  if (hours < 48) return `${hours} h ${minutes % 60} min`;
  return `${Math.floor(hours / 24)} days`;
}

export function sortOpen(incidents: Open[]): Open[] {
  return [...incidents].sort(
    (a, b) =>
      ORDER.indexOf(sevOf(a.impact)) - ORDER.indexOf(sevOf(b.impact)) ||
      Date.parse(b.created_at) - Date.parse(a.created_at),
  );
}

/** Shape plus word carries severity; the hue only reinforces it. */
export function SevIcon({ sev }: { sev: Sev }) {
  return (
    <svg className="sev-icon" viewBox="0 0 18 18" aria-hidden="true">
      {sev === "critical" ? (
        <path d="M9 1.5 16.5 9 9 16.5 1.5 9Z" />
      ) : sev === "major" ? (
        <path d="M9 2 16.5 15.5h-15Z" />
      ) : (
        <circle cx="9" cy="9" r="6.5" />
      )}
    </svg>
  );
}

export function Tile({ slug, name }: { slug: string; name: string }) {
  return (
    <span className="tile" style={{ "--hue": hueOf(slug) } as CSSProperties} aria-hidden="true">
      {initials(name)}
    </span>
  );
}

// The hourly collector on Appwrite writes one public row; these two values are public identifiers.
const APPWRITE = { endpoint: "https://sgp.cloud.appwrite.io/v1", project: "6b103397001d02998dfe" };
const APPWRITE_STALE_MIN = 150; // an hourly collector, with room for one missed run

export type Source = "appwrite" | "worker";
type SiteRow = { ran_at: string; open_json: string };

async function fromAppwrite(): Promise<{ freshness: Freshness; incidents: Open[] }> {
  const reply = await fetch(`${APPWRITE.endpoint}/tablesdb/ops/tables/site/rows/now`, {
    headers: { "X-Appwrite-Project": APPWRITE.project },
  });
  if (!reply.ok) throw new Error(`Appwrite feed: HTTP ${reply.status}`);
  const row = (await reply.json()) as SiteRow;
  const ageMinutes = Math.round((Date.now() - Date.parse(row.ran_at)) / 60_000);
  if (!(ageMinutes <= APPWRITE_STALE_MIN)) throw new Error("Appwrite feed is out of date");
  return {
    freshness: { lastSweepAt: row.ran_at, ageMinutes, stale: false },
    incidents: JSON.parse(row.open_json) as Open[],
  };
}

/** The live feed: freshness and open incidents from the hourly Appwrite collector when its row is
 * recent, otherwise from the Cloudflare Worker (the backup), or an error if neither answers. */
export function useLive() {
  const [freshness, setFreshness] = useState<Freshness | null>(null);
  const [open, setOpen] = useState<Open[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [source, setSource] = useState<Source | null>(null);
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    let alive = true;
    fromAppwrite()
      .then((feed) => {
        if (!alive) return;
        setFreshness(feed.freshness);
        setOpen(feed.incidents);
        setSource("appwrite");
      })
      .catch(() => {
        if (!alive) return;
        if (!API) {
          setError("The data service is not configured yet.");
          return;
        }
        setSource("worker");
        get<Freshness>("/v1/freshness").then(setFreshness).catch((e: Error) => setError(e.message));
        get<{ incidents: Open[] }>("/v1/open-incidents")
          .then((body) => setOpen(body.incidents))
          .catch((e: Error) => setError(e.message));
      });
    const tick = setInterval(() => setNow(Date.now()), 60_000);
    return () => {
      alive = false;
      clearInterval(tick);
    };
  }, []);

  return { freshness, open, error, now, source };
}

export function Ledger({ incidents, now }: { incidents: Open[]; now: number }) {
  return (
    <ul className="rows">
      {sortOpen(incidents).map((i) => {
        const sev = sevOf(i.impact);
        const name = nameOf(i.service);
        return (
          <li key={`${i.service}/${i.id}`} className="row" data-sev={sev}>
            <Tile slug={i.service} name={name} />
            <div className="what">
              <p className="svc">{name}</p>
              <p className="ttl">{i.title}</p>
            </div>
            <p className="sev">
              <SevIcon sev={sev} />
              <span>{LABEL[sev]}</span>
            </p>
            <p className="age">
              Open {openFor(i.created_at, now)}
              <span className="since"> since {i.created_at.replace("T", " ").slice(11, 16)} UTC</span>
            </p>
          </li>
        );
      })}
    </ul>
  );
}
