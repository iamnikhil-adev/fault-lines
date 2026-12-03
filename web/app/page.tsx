"use client";

import Link from "next/link";

import { LABEL, Ledger, ORDER, SevIcon, sevOf, sortOpen, useLive } from "./live";

/** Layered rock; the right-hand block slips down once on load. Decoration only. */
function Strata() {
  const bands: [number, number, string][] = [
    [-100, 150, "var(--s2)"],
    [50, 70, "var(--s4)"],
    [120, 120, "var(--s1)"],
    [240, 280, "var(--s3)"],
    [520, 12, "var(--seam)"],
    [532, 90, "var(--s5)"],
    [622, 260, "var(--s2)"],
  ];
  const draw = (clip: string) => (
    <g clipPath={`url(#${clip})`}>
      {bands.map(([y, h, fill], i) => (
        <rect key={i} x="0" y={y} width="1440" height={h} fill={fill} opacity={fill === "var(--seam)" ? 0.28 : 1} />
      ))}
    </g>
  );
  return (
    <svg
      className="strata"
      data-par="0.18"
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
  const { freshness, open, error, now, source } = useLive();
  const sorted = sortOpen(open ?? []);
  const counts = ORDER.map((sev) => [sev, sorted.filter((i) => sevOf(i.impact) === sev).length] as const);

  return (
    <main id="main">
      <section className="hero" aria-labelledby="top">
        <Strata />
        <div className="sky-far" data-par="0.32" aria-hidden="true" />
        <div className="sky-near" data-par="0.1" aria-hidden="true" />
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
                  : source === "appwrite"
                    ? `Updated once an hour. Last full check ${freshness.ageMinutes} minutes ago.`
                    : `Backup feed. Last full check ${freshness.ageMinutes} minutes ago.`}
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
          <Ledger incidents={open ?? []} now={now} />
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
