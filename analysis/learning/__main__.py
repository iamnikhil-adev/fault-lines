"""python -m analysis.learning <command>   (DATABASE_URL; keys only from the environment)

ready              check the site and write or remove data/state/site_ready.flag
prelabel           pre-label new updates (needs the flag, no halt, GEMINI_API_KEY / XAI_API_KEY)
sample [N]         write data/labelling/weekly-N.json (20 items) for `make label QUEUE=weekly-N`
report N           compare the human labels of week N with the pre-labels; may halt the loop
gate               record the deployed classifier's dev recall
retrain            retrain and promote under the gate rules, when enough new labels exist
models             list the model ids the live APIs report, against the configured ones
resume             remove the halt flag (only after the user has looked at why it halted)
"""

import os
import sys

import psycopg

from analysis.distill import tracked_providers
from analysis.learning import prelabel, providers, retrain, site_ready, state, weekly
from collector.load import DEFAULT_URL


def main() -> None:
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    arg = int(sys.argv[2]) if len(sys.argv) > 2 else None
    url = os.environ.get("DATABASE_URL") or DEFAULT_URL
    if command == "ready":
        print("ready" if site_ready.run() else "not ready (see data/state/loop.log)")
    elif command == "models":
        live = providers.listed_models()
        wanted = {
            "gemini": list(providers.GEMINI_MODELS),
            "groq": [providers.GROQ_MODEL],
            "grok": [providers.GROK_MODEL],
        }
        for name, models in wanted.items():
            print(name, {m: m in live[name] for m in models})
            if not all(m in live[name] for m in models):  # say why: a rejected key or a wrong id
                shown = live[name][:40]
                print("  reported by the API:", shown if shown else "nothing")
    elif command == "resume":
        state.HALT.unlink(missing_ok=True)
        state.log("resume")
    elif command in ("prelabel", "sample", "report", "gate", "retrain"):
        with psycopg.connect(url, autocommit=True) as db:
            if command == "prelabel":
                print(prelabel.run(db, providers.chain(), list(tracked_providers())))
            elif command == "sample":
                print(weekly.sample(db, arg))
            elif command == "report":
                if arg is None:
                    raise SystemExit("report needs the week number")
                print(weekly.report(db, arg, retrain.gate_score(db), retrain.best_gate()))
            elif command == "gate":
                print(retrain.record_gate(db))
            else:
                print(retrain.retrain(db))
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
