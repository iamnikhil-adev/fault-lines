"use client";

import Link from "next/link";

import { Ledger, Tile, useLive } from "../../live";
import { bySlug } from "../../services-data";

export function ServiceView({ slug }: { slug: string }) {
  const s = bySlug[slug];
  const { open, error, now } = useLive();
  if (!s) return null;
  const mine = (open ?? []).filter((i) => i.service === slug);

  return (
    <main id="main" className="wrap read">
      <p className="crumb">
        <Link href="/services" prefetch={false}>
          All services
        </Link>
      </p>

      <header className="svc-head">
        <Tile slug={s.slug} name={s.name} />
        <div>
          <h1>{s.name}</h1>
          <p className="meta">
            {s.role === "upstream" ? "Upstream provider" : "Downstream service"}, {s.category}
          </p>
        </div>
      </header>

      <p className="lead">
        {s.role === "upstream"
          ? "Other services on this site are tested for following this provider's outages."
          : "This service is tested for following the outages of upstream providers."}
      </p>
      <p className="actions">
        <a className="btn" href={s.url} rel="noreferrer">
          Open its status page
        </a>
      </p>

      <section className="ledger" aria-labelledby="open-h">
        <h2 id="open-h">Open now</h2>
        {error ? (
          <p role="alert" className="notice">
            {error}
          </p>
        ) : open === null ? (
          <p className="empty">Reading the station log…</p>
        ) : mine.length === 0 ? (
          <p className="empty">Nothing is open for {s.name} right now.</p>
        ) : (
          <Ledger incidents={mine} now={now} />
        )}
      </section>

      <p className="lead later">
        This page shows live incidents only. History, dependencies and duration estimates appear
        here once the full data is loaded and the pre-registered tests have run.
      </p>
    </main>
  );
}
