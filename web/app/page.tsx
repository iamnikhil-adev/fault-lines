"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

const API = process.env.NEXT_PUBLIC_API_URL ?? "";

type Freshness = { lastSweepAt: string | null; ageMinutes: number | null; stale: boolean };
type Open = { service: string; id: string; title: string; impact: string; created_at: string };

async function get<T>(path: string): Promise<T> {
  const reply = await fetch(`${API}${path}`);
  if (!reply.ok) throw new Error(`${path}: HTTP ${reply.status}`);
  return (await reply.json()) as T;
}

export default function Home() {
  const [freshness, setFreshness] = useState<Freshness | null>(null);
  const [open, setOpen] = useState<Open[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!API) {
      setError("The data service is not configured yet.");
      return;
    }
    get<Freshness>("/v1/freshness").then(setFreshness).catch((e: Error) => setError(e.message));
    get<{ incidents: Open[] }>("/v1/open-incidents")
      .then((body) => setOpen(body.incidents))
      .catch((e: Error) => setError(e.message));
  }, []);

  return (
    <main>
      <h1>Fault Lines</h1>
      <p className="lede">Which internet services go down together, from public status pages.</p>

      {error && <p role="alert">{error}</p>}
      {freshness?.stale && (
        <p role="status" className="stale">
          Data may be out of date: the last full check was{" "}
          {freshness.ageMinutes === null ? "never" : `${freshness.ageMinutes} minutes ago`}.
        </p>
      )}
      {freshness && !freshness.stale && (
        <p>Checked {freshness.ageMinutes} minutes ago.</p>
      )}

      <p>
        <Link href="/methods">Methods and limits</Link>
      </p>

      <h2>Open incidents</h2>
      {open === null ? (
        <p>Loading…</p>
      ) : open.length === 0 ? (
        <p>No open incidents among the tracked services.</p>
      ) : (
        <table>
          <thead>
            <tr>
              <th scope="col">Service</th>
              <th scope="col">Incident</th>
              <th scope="col">Impact</th>
              <th scope="col">Started (UTC)</th>
            </tr>
          </thead>
          <tbody>
            {open.map((i) => (
              <tr key={`${i.service}/${i.id}`}>
                <td>{i.service}</td>
                <td>{i.title}</td>
                <td>{i.impact}</td>
                <td>{i.created_at.replace("T", " ").slice(0, 16)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </main>
  );
}
