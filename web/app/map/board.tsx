"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { LABEL, ORDER, SevIcon, Tile, type Sev, sevOf, useLive } from "../live";
import { services } from "../services-data";
import "./map.css";

/** The worst open severity per service, and how many incidents are open. */
function summarise(open: { service: string; impact: string }[]) {
  const by = new Map<string, { sev: Sev; n: number }>();
  for (const i of open) {
    const sev = sevOf(i.impact);
    const cur = by.get(i.service);
    by.set(i.service, {
      sev: !cur || ORDER.indexOf(sev) < ORDER.indexOf(cur.sev) ? sev : cur.sev,
      n: (cur?.n ?? 0) + 1,
    });
  }
  return by;
}

export function Board() {
  const { freshness, open, error } = useLive();
  const [onlyOpen, setOnlyOpen] = useState(false);
  const status = useMemo(() => summarise(open ?? []), [open]);

  const groups = useMemo(() => {
    const out = new Map<string, typeof services>();
    for (const s of services) {
      if (onlyOpen && !status.has(s.slug)) continue;
      out.set(s.category, [...(out.get(s.category) ?? []), s]);
    }
    return [...out.entries()].sort(([a], [b]) => a.localeCompare(b));
  }, [onlyOpen, status]);

  return (
    <main id="main" className="wrap map">
      <h1>Live map</h1>
      <p className="lead">
        Every tracked service by category. A marked tile has at least one open incident; the shape
        and the word give its worst severity, and the number is how many are open.
      </p>
      <div className="map-bar">
        <label>
          <input type="checkbox" checked={onlyOpen} onChange={(e) => setOnlyOpen(e.target.checked)} />{" "}
          Only services with an open incident
        </label>
        <p aria-live="polite" className="map-count">
          {open === null ? "Reading the station log…" : `${status.size} of ${services.length} services affected`}
          {freshness && !freshness.stale ? ` · last full check ${freshness.ageMinutes} min ago` : ""}
        </p>
      </div>
      {error ? (
        <p role="alert" className="notice">
          {error}
        </p>
      ) : null}
      {groups.length === 0 ? <p className="empty">No service matches.</p> : null}
      {groups.map(([category, list]) => (
        <section key={category} aria-labelledby={`c-${category}`} className="map-group">
          <h2 id={`c-${category}`}>{category}</h2>
          <ul className="map-grid">
            {list.map((s) => {
              const st = status.get(s.slug);
              return (
                <li key={s.slug} data-sev={st?.sev ?? "ok"} className={st ? "map-cell on" : "map-cell"}>
                  <Link href={`/services/${s.slug}`} prefetch={false}>
                    <Tile slug={s.slug} name={s.name} />
                    <span className="map-name">{s.name}</span>
                    <span className="map-state">
                      {st ? (
                        <>
                          <SevIcon sev={st.sev} />
                          {LABEL[st.sev]}
                          {st.n > 1 ? `, ${st.n} open` : ""}
                        </>
                      ) : open === null ? (
                        ""
                      ) : (
                        "No open incident"
                      )}
                    </span>
                  </Link>
                </li>
              );
            })}
          </ul>
        </section>
      ))}
    </main>
  );
}
