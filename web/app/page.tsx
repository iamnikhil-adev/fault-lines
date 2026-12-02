"use client";

import Link from "next/link";
import { type CSSProperties, useEffect, useState } from "react";

const API = process.env.NEXT_PUBLIC_API_URL ?? "";

type Freshness = { lastSweepAt: string | null; ageMinutes: number | null; stale: boolean };
type Open = { service: string; id: string; title: string; impact: string; created_at: string };
type Sev = "critical" | "major" | "minor" | "none";

const ORDER: Sev[] = ["critical", "major", "minor", "none"];
const LABEL: Record<Sev, string> = {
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

const sevOf = (impact: string): Sev => (ORDER.includes(impact as Sev) ? (impact as Sev) : "none");

/** A stable hue per service name: colour follows the entity, never its rank. */
function hueOf(slug: string): string {
  let hash = 0;
  for (const ch of slug) hash = (hash * 31 + ch.charCodeAt(0)) >>> 0;
  return IDENTITY[hash % IDENTITY.length]!;
}

const nameOf = (slug: string): string =>
  slug
    .split("-")
    .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
    .join(" ");

const initials = (slug: string): string =>
  slug
    .split("-")
    .map((w) => w.charAt(0))
    .join("")
    .slice(0, 2)
    .toUpperCase();

function openFor(createdAt: string, now: number): string {
  const minutes = Math.max(0, Math.round((now - Date.parse(createdAt)) / 60_000));
  if (minutes < 60) return `${minutes} min`;
  const hours = Math.floor(minutes / 60);
  if (hours < 48) return `${hours} h ${minutes % 60} min`;
  return `${Math.floor(hours / 24)} days`;
}

/** Shape plus word carries severity; the hue only reinforces it. */
function SevIcon({ sev }: { sev: Sev }) {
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

/** Layered rock; the right-hand block slips down once on load. Decoration only. */
function Strata() {
  const bands: [number, number, string][] = [
    [-100, 150, "var(--s2)"],
    [50, 70, "var(--s4)"],
    [120, 120, "var(--s1)"],
    [240, 280, "var(--s3)"],
    [520, 12, "var(--id-3)"],
    [532, 90, "var(--s5)"],
    [622, 260, "var(--s2)"],
  ];
  const draw = (clip: string) => (
    <g clipPath={`url(#${clip})`}>
      {bands.map(([y, h, fill], i) => (
        <rect key={i} x="0" y={y} width="1440" height={h} fill={fill} opacity={fill === "var(--id-3)" ? 0.28 : 1} />
      ))}
    </g>
  );
  return (
    <svg
      className="strata"
      viewBox="0 0 1440 640"
      preserveAspectRatio="xMidYMid slice"
      aria-hidden="true"
      focusable="false"
    >
      <defs>
        <clipPath id="left">
          <polygon points="0,-200 880,-200 760,900 0,900" />
        </clipPath>
        <clipPath id="right">
          <polygon points="880,-200 1500,-200 1500,900 760,900" />
        </clipPath>
      </defs>
      {draw("left")}
      <g className="slip">{draw("right")}</g>
      <line
        className="fault-line"
        x1="880"
        y1="-200"
        x2="760"
        y2="900"
        stroke="var(--minor)"
        strokeOpacity="0.32"
        strokeWidth="2"
        vectorEffect="non-scaling-stroke"
      />
    </svg>
  );
}

export default function Home() {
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

  const sorted = [...(open ?? [])].sort(
    (a, b) =>
      ORDER.indexOf(sevOf(a.impact)) - ORDER.indexOf(sevOf(b.impact)) ||
      Date.parse(b.created_at) - Date.parse(a.created_at),
  );
  const counts = ORDER.map((sev) => [sev, sorted.filter((i) => sevOf(i.impact) === sev).length] as const);

  return (
    <main id="main">
      <section className="hero" aria-labelledby="top">
        <Strata />
        <div className="wrap hero-in">
          <h1 id="top" className="rise">
            Which internet services fail together?
          </h1>
          <p className="sub rise">A survey of public status pages, and of which outages follow which.</p>

          <div className="readout rise" aria-live="polite">
            <p className="count">
              <span className="n">{open === null ? "–" : open.length}</span>
              <span className="t">open incidents among the tracked services</span>
            </p>
            <ul className="split" aria-label="Open incidents by severity">
              {counts
                .filter(([, n]) => n > 0)
                .map(([sev, n]) => (
                  <li key={sev} data-sev={sev}>
                    <SevIcon sev={sev} />
                    <span>
                      {n} {LABEL[sev].toLowerCase()}
                    </span>
                  </li>
                ))}
            </ul>
            {freshness && (
              <p className={freshness.stale ? "checked stale" : "checked"} role={freshness.stale ? "status" : undefined}>
                {freshness.stale
                  ? `Data may be out of date: the last full check was ${
                      freshness.ageMinutes === null ? "never" : `${freshness.ageMinutes} minutes ago`
                    }.`
                  : `Last full check ${freshness.ageMinutes} minutes ago.`}
              </p>
            )}
          </div>

          {error && (
            <p role="alert" className="notice">
              {error}
            </p>
          )}

          <div className="actions rise">
            <a className="btn" href="#open">
              See what is open now
            </a>
            <Link className="textlink" href="/methods" prefetch={false}>
              How it is measured
            </Link>
          </div>
        </div>
      </section>

      <section className="ledger wrap" id="open" aria-labelledby="open-h">
        <h2 id="open-h">Open now</h2>
        <p className="lead">
          Incidents a status page has declared and not yet resolved. Scheduled maintenance is left out.
        </p>
        {open === null && !error ? (
          <p className="empty">Reading the station log…</p>
        ) : open !== null && open.length === 0 ? (
          <p className="empty">Nothing is open among the tracked services right now.</p>
        ) : (
          <ul className="rows">
            {sorted.map((i) => {
              const sev = sevOf(i.impact);
              return (
                <li key={`${i.service}/${i.id}`} className="row" data-sev={sev}>
                  <span className="tile" style={{ "--hue": hueOf(i.service) } as CSSProperties} aria-hidden="true">
                    {initials(i.service)}
                  </span>
                  <div className="what">
                    <p className="svc">{nameOf(i.service)}</p>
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
        )}
      </section>

      <section className="about wrap" aria-labelledby="about-h">
        <h2 id="about-h">What this site measures</h2>
        <dl className="defs">
          <div>
            <dt>Dependencies</dt>
            <dd>How often an outage at one service is followed soon after by an outage at another, against the same series shifted by whole weeks.</dd>
          </div>
          <div>
            <dt>Duration</dt>
            <dd>How long an open incident is likely to last, using only what was known when it was first posted.</dd>
          </div>
          <div>
            <dt>Limits</dt>
            <dd>
              These are disclosed incidents, not all outages, and a link in time is not a cause.{" "}
              <Link href="/methods" prefetch={false}>
                Read the full method and its limits.
              </Link>
            </dd>
          </div>
        </dl>
      </section>
    </main>
  );
}
