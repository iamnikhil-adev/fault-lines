"use client";

import { useEffect, useState } from "react";
import { API, useLive } from "../live";

type Release = { id: string; dataCutoff: string } | null;
type Slo = { status: string; p95_minutes?: number; slo_minutes: number; samples?: number };

const when = (iso: string) => `${iso.slice(0, 16).replace("T", " ")} UTC`;

export function Panel() {
  const { freshness, error, source } = useLive();
  const [release, setRelease] = useState<Release | undefined>(undefined);
  const [slo, setSlo] = useState<Slo | null | undefined>(undefined);
  useEffect(() => {
    const read = async (path: string) => {
      const reply = await fetch(`${API}${path}`);
      if (!reply.ok) throw new Error(`HTTP ${reply.status}`);
      return reply.json();
    };
    read("/v1/freshness").then(
      (body) => setRelease(body.release ?? null),
      () => setRelease(null),
    );
    read("/v1/slo").then(setSlo, () => setSlo(null));
  }, []);

  return (
    <dl>
      <dt>Last sweep of the status pages</dt>
      <dd>
        {freshness?.lastSweepAt
          ? `${when(freshness.lastSweepAt)}, ${freshness.ageMinutes} minutes ago`
          : (error ?? "Checking…")}
      </dd>
      <dt>Collector</dt>
      <dd>
        {source === "appwrite"
          ? "Running (hourly)"
          : source === "worker"
            ? "Not answering: showing the older backup feed"
            : "Checking…"}
      </dd>
      <dt>Last data release</dt>
      <dd>
        {release
          ? `${release.id}, data up to ${when(release.dataCutoff)}`
          : release === null
            ? "Unavailable"
            : "Checking…"}
      </dd>
      <dt>Freshness target over 30 days</dt>
      <dd>
        {slo?.p95_minutes !== undefined
          ? `95% of the time within ${slo.p95_minutes} minutes (target ${slo.slo_minutes}), ${slo.status === "ok" ? "met" : "missed"}, ${slo.samples} samples. Measured on the feed into the database, once a day.`
          : slo === undefined
            ? "Checking…"
            : "No measurement available"}
      </dd>
    </dl>
  );
}
