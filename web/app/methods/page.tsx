import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Methods and limits · Fault Lines",
  description: "How the data is collected, what is measured, and what the numbers cannot show.",
};

const REPO = "https://github.com/iamnikhil-adev/fault-lines";

export default function Methods() {
  return (
    <main id="main" className="wrap read">
      <h1>Methods and limits</h1>

      <div className="prose">
        <h2>What is collected</h2>
        <p>
          Public incident histories from the status pages of about 250 services, plus Google Cloud
          and AWS. Pages are read at no more than one request per second each, only where their
          robots.txt allows it. Scheduled maintenance is left out. Raw pages are never republished;
          this site shows titles and short excerpts with links.
        </p>
        <p>
          The live view is refreshed once an hour by a collector that runs on a free hosting tier,
          so an incident can show up to about an hour after a status page posts it. The page says
          how long ago the last full check was.
        </p>

        <h2>What is measured</h2>
        <ul>
          <li>
            <strong>Dependencies.</strong> For a pair of services, how often an outage at one is
            followed within a short window by an outage at the other, compared with the same series
            shifted by whole weeks. Tests are corrected for the number of pairs tried.
          </li>
          <li>
            <strong>Duration.</strong> How long an open incident will last, estimated only from what
            was known when the incident was first posted.
          </li>
          <li>
            <strong>Extraction.</strong> Which provider an update names as involved, read by a
            language model that runs on the author&apos;s own machine and checked against hand
            labels.
          </li>
        </ul>
        <p>
          The thresholds, the splits and the metrics were written down and committed before any
          analysis (see the{" "}
          <a href={`${REPO}/blob/main/docs/preregistration.md`}>pre-registration</a>). Anything that
          changes later is listed in the deviations file.
        </p>

        <h2>What the numbers cannot show</h2>
        <ul>
          <li>
            Companies choose what to disclose and how fast. These are disclosed incidents, not all
            outages.
          </li>
          <li>
            Two outages that line up in time are statistically associated. That does not show that
            one caused the other; a cause is stated only when the provider says so, with a link.
          </li>
          <li>
            If many services fail at once because of one large event, pairs inside it look related.
            Such hours are excluded from the tests and reported separately.
          </li>
          <li>A chain of dependencies can make a distant provider look like a direct one.</li>
          <li>
            The live collector runs on Cloudflare, which is also a monitored provider. During a
            Cloudflare outage this page can lag, and the banner on the home page says so.
          </li>
        </ul>

        <p>
          Source, plan and every decision: <a href={REPO}>the repository</a>.
        </p>
      </div>
    </main>
  );
}
