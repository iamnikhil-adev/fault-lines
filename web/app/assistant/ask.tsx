"use client";

import { useEffect, useRef, useState } from "react";
import { API, nameOf } from "../live";

type Upstream = {
  feedAt: string;
  incidents: {
    service: string;
    id: string;
    title: string;
    alsoSeen: { service: string; hits: number; of: number; openNow: boolean }[];
  }[];
};
type Entry = { s: string; d: string; t: string; first: string; last?: string };

const getJson = async <T,>(path: string): Promise<T> => {
  const reply = await fetch(`${API}${path}`);
  if (!reply.ok) throw new Error(`HTTP ${reply.status}`);
  return (await reply.json()) as T;
};

export function UpstreamNow() {
  const [data, setData] = useState<Upstream | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    getJson<Upstream>("/v1/upstream-now").then(setData, () => setFailed(true));
  }, []);

  if (failed) return <p role="status">The live feed is unavailable, so no answer is given.</p>;
  if (!data) return <p role="status">Checking…</p>;
  if (!data.incidents.length)
    return <p>No open incident is at a service that others on the map tend to follow.</p>;
  return (
    <>
      <p>
        Feed read {data.feedAt.slice(0, 16).replace("T", " ")} UTC. The map is exploratory: these
        are services that have tended to fail soon after, not proven dependencies.
      </p>
      <ul>
        {data.incidents.map((i) => (
          <li key={`${i.service}/${i.id}`}>
            <strong>{nameOf(i.service)}</strong>: {i.title}
            <br />
            Often followed by:{" "}
            {i.alsoSeen
              .map(
                (a) =>
                  `${nameOf(a.service)} (${a.hits} of ${a.of}${a.openNow ? ", open now" : ""})`,
              )
              .join("; ")}
          </li>
        ))}
      </ul>
    </>
  );
}

export function Search() {
  const [query, setQuery] = useState("");
  const [index, setIndex] = useState<Entry[] | null>(null);
  const [failed, setFailed] = useState(false);
  const asked = useRef(false);
  // the index is a few MB, so it is fetched only once the reader reaches for the box
  const load = () => {
    if (asked.current) return;
    asked.current = true;
    getJson<Entry[]>("/v1/search-index").then(setIndex, () => setFailed(true));
  };

  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  const hits =
    index && words.length
      ? index.filter((e) => {
          const text = `${nameOf(e.s)} ${e.t} ${e.first} ${e.last ?? ""}`.toLowerCase();
          return words.every((w) => text.includes(w));
        })
      : [];

  return (
    <>
      <label>
        Words to find{" "}
        <input
          type="search"
          value={query}
          onFocus={load}
          onChange={(e) => {
            load();
            setQuery(e.target.value);
          }}
        />
      </label>
      <p role="status">
        {failed
          ? "The search index is not available right now."
          : words.length
            ? index
              ? `${hits.length} incidents match${hits.length > 20 ? ", newest 20 shown" : ""}.`
              : "Loading the index…"
            : ""}
      </p>
      <ul>
        {hits.slice(0, 20).map((e, n) => (
          <li key={n}>
            <strong>{nameOf(e.s)}</strong>, {e.d}: {e.t}
            <br />
            {e.last ?? e.first}
          </li>
        ))}
      </ul>
    </>
  );
}
