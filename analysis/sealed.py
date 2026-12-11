"""Step 7.1: every extraction method scored with G4's metric, from answers already stored.

Nothing is run or trained here. The sealed test is scored once: the result file is never
overwritten. `dev` only prints.

Usage: python -m analysis.sealed dev|test   (DATABASE_URL)
"""

import json
import os
import sys

import psycopg

from analysis.extract import MODEL_REVISION, PROMPT_VERSION
from analysis.fallback import fill, first_named
from analysis.g4 import SAMPLES, score
from analysis.keywords import named_providers
from collector.load import DEFAULT_URL
from collector.probe_candidates import ROOT

OUT = ROOT / "docs" / "results" / "sealed-test-methods.json"
CLASSIFIER = ROOT / "docs" / "results" / "classifier.json"
QUERY = (
    "select l.fields_jsonb->>'upstream_named', e.upstream_named, c.upstream_named,"
    " i.service_slug, u.body from label l join incident_update u on u.uid = l.update_uid"
    " join incident i on i.uid = u.incident_uid"
    " left join extraction e on e.update_uid = l.update_uid"
    " and e.model_revision = %s and e.prompt_version = %s"
    " left join extraction c on c.update_uid = l.update_uid"
    " and c.model_revision = %s and c.prompt_version = 'clf1'"
    " where l.split = %s and l.round = 1"
)


def main() -> None:
    split = sys.argv[1]
    if split == "test" and OUT.exists():
        raise SystemExit(f"{OUT.name} exists: the sealed test is scored once")
    revision = json.loads(CLASSIFIER.read_text(encoding="utf-8"))["model_revision"]
    with psycopg.connect(os.environ.get("DATABASE_URL") or DEFAULT_URL) as connection:
        params = (MODEL_REVISION, PROMPT_VERSION, revision, split)
        rows = connection.execute(QUERY, params).fetchall()
    missing = sum(llm is None or clf is None for _, llm, clf, _, _ in rows)
    if not rows or missing:
        raise SystemExit(f"{len(rows)} labelled items, {missing} without a stored answer")
    frame = json.loads(SAMPLES.read_text(encoding="utf-8"))
    share = frame["frame_keyword_hits"] / frame["frame_updates"]
    hit = [bool(named_providers(body, slug)) for *_, slug, body in rows]
    answers = {
        "llm": [llm for _, llm, _, _, _ in rows],
        "llm_with_fallback": [fill(llm, body, slug) for _, llm, _, slug, body in rows],
        "classifier": [clf for _, _, clf, _, _ in rows],
        "regex": [first_named(body, slug) or "none" for *_, slug, body in rows],
    }
    result = {
        method: score([(row[0], a, h) for row, a, h in zip(rows, given, hit, strict=True)], share)
        for method, given in answers.items()
    }
    text = json.dumps(result, indent=2) + "\n"
    if split == "test":
        OUT.write_text(text, encoding="utf-8")
    for method, r in result.items():
        print(
            f"{split} {method}: recall {r['recall']:.1%} ({r['recovered']}/{r['positives']}),"
            f" precision {r['precision']:.1%}, reweighted recall {r['reweighted_recall']:.1%}"
        )


if __name__ == "__main__":
    main()
