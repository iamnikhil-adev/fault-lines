"use client";

import Link from "next/link";
import { useMemo, useState } from "react";

import { LABEL, ORDER, SevIcon, Tile, sevOf, useLive } from "../live";
import { type ServiceInfo, services } from "../services-data";

const byName = (a: ServiceInfo, b: ServiceInfo): number => a.name.localeCompare(b.name);

function Item({ s, worst }: { s: ServiceInfo; worst: { n: number; sev: (typeof ORDER)[number] } | undefined }) {
  return (
    <li>
      <Link href={`/services/${s.slug}`} prefetch={false} className="dir-link">
        <Tile slug={s.slug} name={s.name} />
        <span className="dir-text">
          <span className="svc">{s.name}</span>
          <span className="cat">{s.category}</span>
        </span>
        {worst && (
          <span className="dir-open" data-sev={worst.sev}>
            <SevIcon sev={worst.sev} />
            <span>
              {worst.n} open
              <span className="sr"> , worst is {LABEL[worst.sev].toLowerCase()}</span>
            </span>
          </span>
        )}
      </Link>
    </li>
  );
}

export function Directory() {
  const { open } = useLive();
  const [query, setQuery] = useState("");

  const worst = useMemo(() => {
    const map = new Map<string, { n: number; sev: (typeof ORDER)[number] }>();
    for (const i of open ?? []) {
      const sev = sevOf(i.impact);
      const seen = map.get(i.service);
      map.set(i.service, {
        n: (seen?.n ?? 0) + 1,
        sev: seen && ORDER.indexOf(seen.sev) < ORDER.indexOf(sev) ? seen.sev : sev,
      });
    }
    return map;
  }, [open]);

  const needle = query.trim().toLowerCase();
  const shown = services.filter(
    (s) => !needle || `${s.name} ${s.slug} ${s.category}`.toLowerCase().includes(needle),
  );
  const groups: [string, string, ServiceInfo[]][] = [
    ["Upstream providers", "Declared in advance as services others build on.", shown.filter((s) => s.role === "upstream").sort(byName)],
    ["Downstream services", "Tested for following the outages of the providers above.", shown.filter((s) => s.role === "downstream").sort(byName)],
  ];

  return (
    <main id="main" className="wrap read">
      <h1>Services</h1>
      <p className="lead">
        The {services.length} status pages the collector reads. Open incidents are live.
      </p>

      <div className="find">
        <label htmlFor="find">Find a service</label>
        <input
          id="find"
          type="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          autoComplete="off"
          placeholder="Name or category, for example database"
        />
        <p role="status" className="count-note">
          {shown.length} of {services.length} shown
        </p>
      </div>

      {groups.map(([title, note, list]) =>
        list.length === 0 ? null : (
          <section key={title} className="dir" aria-labelledby={title.replace(/\s/g, "-")}>
            <h2 id={title.replace(/\s/g, "-")}>
              {title} <span className="n">{list.length}</span>
            </h2>
            <p className="lead">{note}</p>
            <ul className="dir-list">
              {list.map((s) => (
                <Item key={s.slug} s={s} worst={worst.get(s.slug)} />
              ))}
            </ul>
          </section>
        ),
      )}
    </main>
  );
}
