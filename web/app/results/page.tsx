import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Results · Fault Lines",
  description:
    "Every headline number with its baseline, the losses, the gates that failed and the limits.",
};

const REPO = "https://github.com/iamnikhil-adev/fault-lines";
const FILE = (path: string) => `${REPO}/blob/main/${path}`;
const PREREG = "b4df4fb705ca943a07c3f4c7302c8b37af2ef070";

/** Where a section's numbers come from: the command, the script and the output it wrote. */
function Source(props: { cmd: string; script: string; outputs: string[] }) {
  return (
    <p className="source">
      Produced by <code>{props.cmd}</code> (
      <a href={FILE(props.script)}>{props.script}</a>), output{" "}
      {props.outputs.map((o, i) => (
        <span key={o}>
          {i > 0 && ", "}
          <a href={FILE(o)}>{o}</a>
        </span>
      ))}
      .
    </p>
  );
}

function Table(props: { caption: string; head: string[]; rows: string[][] }) {
  return (
    <div
      className="table-wrap"
      tabIndex={0}
      role="region"
      aria-label={props.caption}
    >
      <table>
        <caption>{props.caption}</caption>
        <thead>
          <tr>
            {props.head.map((h) => (
              <th key={h} scope="col">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {props.rows.map((r) => (
            <tr key={r[0]}>
              {r.map((c, i) =>
                i === 0 ? (
                  <th key={c} scope="row">
                    {c}
                  </th>
                ) : (
                  <td key={c + i}>{c}</td>
                ),
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function Results() {
  return (
    <main id="main" className="wrap read">
      <h1>Results</h1>
      <div className="prose">
        <p>
          Thresholds were committed before any analysis (commit{" "}
          <a href={`${REPO}/commit/${PREREG}`}>{PREREG.slice(0, 10)}</a>, the{" "}
          <a href={FILE("docs/preregistration.md")}>pre-registration</a>). Two
          pre-registered gates failed; both are reported first.
        </p>

        <h2>Gates that failed</h2>
        <Table
          caption="Failed gates"
          head={["Gate", "Result", "Line", "What changed"]}
          rows={[
            [
              "G3 signal: do upstream outages precede downstream outages?",
              "p = 0.42, lift 1.06 (22 hits, 20.7 expected)",
              "p < 0.05",
              "The project is incident analytics, duration estimates and a cited assistant. The dependency map below is exploratory.",
            ],
            [
              "G4 extraction: does the local model name the upstream?",
              "Sealed test: 77.1% recall (84 of 109), 95.5% precision",
              "80% recall",
              "Shipped on a fallback: the gazetteer fills the model's gaps. Scored later on the sealed test: 80.7% recall, 87.1% precision.",
            ],
          ]}
        />
        <p>
          Prompt history: v1 23.1% on dev; v2 73.1% on dev (tuned on dev, so
          reported as tuned); then v5, chosen on a second hand-labelled set
          (92.0% recall) with dev as a single check (90.4%) and the sealed test
          scored once (77.1%). The sealed test number is the one that counts; it
          is lower than the two sets used while choosing the prompt. One shell
          slip ran an interim prompt on dev; it is logged in the{" "}
          <a href={FILE("docs/decisions.md")}>decisions</a>.
        </p>
        <Source
          cmd="make g3-full"
          script="analysis/g3.py"
          outputs={["docs/results/g3-full.json"]}
        />
        <Source
          cmd="make g4"
          script="analysis/g4.py"
          outputs={["docs/results/g4-test-v5.json", "docs/results/g4.json"]}
        />

        <h2>Duration of an open incident</h2>
        <Table
          caption="Test set, incidents from 2025 onward (n = 26,877)"
          head={[
            "Model",
            "C-index",
            "Median abs log error",
            "80% interval coverage",
          ]}
          rows={[
            ["Provider median (baseline)", "0.610", "0.897", "0.76 to 0.78"],
            ["XGBoost AFT", "0.635", "0.902", "0.57 to 0.70 (under-covers)"],
            ["Hazard net", "0.647", "0.853", "0.74 to 0.79"],
          ]}
        />
        <p>
          The hazard net ranks incidents best, but the gain over the provider
          median is small, and the AFT loses to the baseline on error and on
          interval coverage.
        </p>
        <Source
          cmd="make models"
          script="analysis/run_models.py"
          outputs={["docs/results-draft.md"]}
        />
        <p>
          Prospective check on live predictions: of 20 incidents scored while
          open (3 to 5 December) and resolved since, the 80% interval held 65%
          (30% ended before its p10), and the p50 overestimated the remaining
          time (median error 2,300 minutes). A small sample, but live the hazard
          net runs long.
        </p>
        <Source
          cmd="make prospective"
          script="analysis/prospective.py"
          outputs={["docs/results/prospective.json"]}
        />

        <h2>Dependency map (exploratory)</h2>
        <p>
          Window 60 minutes, chosen by the AUC of provider-stated pairs (0.644,
          against 0.631 at 15 minutes and 0.625 at 30). 6,188 pairs tested (270
          services, Google Cloud included); 65 pass a 5% false discovery rate.
          On shifted real series nothing passes (0 of 6,188; 2.5% below p =
          0.05, as expected). In 2024 to 2026, 44 of the 65 edges are also
          individually significant, and stated pairs rank above unstated ones
          with AUC 0.632. Hand check of the top 20 edges of the earlier 42-edge
          map against public documentation: 4 are documented technical
          dependencies, 2 documented but not service-critical uses, 6 are
          products of one owner, and 8 have no documentation found ({" "}
          <a href={FILE("docs/edge-checks.md")}>edge-checks.md</a>). Several of
          the strongest edges join products of one company (Bitbucket, Jira,
          Confluence), which is shared ownership, not provider dependence. The
          pooled test (G3) did not support a general upstream link, so treat
          single edges as leads. Stated pairs come from the local model with the
          fallback on a 10,000-update sample.
        </p>
        <Source
          cmd="make window"
          script="analysis/run_deps.py"
          outputs={["docs/results/window.json"]}
        />
        <Source
          cmd="make map"
          script="analysis/run_map.py"
          outputs={["docs/results/dependency_map.json"]}
        />

        <h2>Upstream-naming classifier</h2>
        <Table
          caption="Hand labels, distilled classifier (bge-small), not the sealed test"
          head={["Set", "Named recall", "Named precision"]}
          rows={[
            ["dev (100)", "92.3%", "78.7%"],
            ["tune (100)", "96.6%", "86.7%"],
            ["stratum (100, non-keyword)", "2 of 3", "25.0%"],
          ]}
        />
        <p>
          Prefilter recall on dev plus stratum is 75.3%: the classifier mostly
          misses updates that point at an outside party without naming it. It
          scored 82.6% recall and 86.5% precision on the sealed test (a keyword
          regex: 80.7% and 88.0%); the gate was set on the LLM, so it stays
          failed. Model card:{" "}
          <a href={FILE("docs/models.md")}>models.md</a>.
        </p>
        <Source
          cmd="make classifier"
          script="analysis/run_classifier.py"
          outputs={["docs/results/classifier.json"]}
        />

        <h2>Retrieval and answers: weak retrieval</h2>
        <p>
          100 questions were drafted from the data and then checked by the
          author with help from an AI tool, so this is not an independent human
          check: 88 of 240 gold ids were wrong and removed, and 12 answerable
          questions with no correct update left were dropped. On the remaining
          68 answerable questions, hybrid retrieval puts a gold update in the
          top 5 for 24 (35.3%; titles 50%, snippets 14%, &quot;is it
          upstream&quot; 37%), down from 43.8% on the unchecked draft. The
          assistant answered 64 of the 68 and abstained on all 20 unanswerable
          questions. Only 18 of its 64 answers cite a gold update. In a separate
          faithfulness sample, drawn from the unchecked draft questions, 32 of
          36 answers were marked fully supported by their sources (marked with AI
          help).
        </p>
        <Source
          cmd="make rag-eval"
          script="rag/run_eval.py"
          outputs={["docs/results/rag-recall.json"]}
        />

        <h2>Not done yet</h2>
        <ul>
          <li>Publishing the research snapshot that make reproduce starts from.</li>
        </ul>
        <p>
          Every deviation from the plan is in the{" "}
          <a href={FILE("docs/deviations.md")}>deviations file</a>.
        </p>
      </div>
    </main>
  );
}
