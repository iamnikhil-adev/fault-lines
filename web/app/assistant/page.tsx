import type { Metadata } from "next";
import curated from "./curated.json";
import { Search, UpstreamNow } from "./ask";

export const metadata: Metadata = {
  title: "Assistant · Fault Lines",
  description: "What is broken upstream now, search of the last six months, and reviewed answers.",
};

export default function Assistant() {
  return (
    <main id="main" className="wrap read">
      <h1>Assistant</h1>
      <div className="prose">
        <h2>Is it upstream now?</h2>
        <UpstreamNow />

        <h2>Search the last six months</h2>
        <Search />

        <h2>Reviewed questions</h2>
        <p>
          Answers written by a local model from the incident records, then checked by hand. Only the
          ones that passed are shown. Older incidents are outside what the search covers.
        </p>
        {curated.map((item) => (
          <details key={item.question}>
            <summary>{item.question}</summary>
            <p>{item.answer}</p>
            <ul>
              {item.sources.map((s) => (
                <li key={s.n}>
                  [{s.n}] {s.service}, {s.date}: {s.title}
                </li>
              ))}
            </ul>
          </details>
        ))}
      </div>
    </main>
  );
}
