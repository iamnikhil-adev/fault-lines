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

/** The live feed: freshness, open incidents, an error if the service is unreachable. */
export function useLive() {
  const [freshness, setFreshness] = useState<Freshness | null>(null);
  const [open, setOpen] = useState<Open[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    if (!API) {
      setError("The data service is not configured yet.");
      return;
    }
    get<Freshness>("/v1/freshness").then(setFreshness).catch((e: Error) => setError(e.message));
    get<{ incidents: Open[] }>("/v1/open-incidents")
      .then((body) => setOpen(body.incidents))
      .catch((e: Error) => setError(e.message));
    const tick = setInterval(() => setNow(Date.now()), 60_000);
    return () => clearInterval(tick);
  }, []);

  return { freshness, open, error, now };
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
