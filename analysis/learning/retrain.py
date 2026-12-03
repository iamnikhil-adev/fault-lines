"""Gate scoring and the retrain-and-promote step of the learning loop.

The gate is the dev set (100 hand-labelled updates, 52 positives): it is never trained on and
the sealed test set stays sealed. `gate` records the deployed classifier's dev recall in
docs/results/gate-history.jsonl; `retrain` runs only after MIN_NEW_LABELS new human-checked
weekly labels, trains a candidate, and promotes it only under gates.promote. Every attempt is
logged to docs/results/promotions.jsonl, promoted or not.
"""

import hashlib
import json
import os
import subprocess
import sys
from datetime import UTC, datetime
from typing import Any

import psycopg

from analysis.learning import gates, state
from collector.probe_candidates import ROOT

Connection = psycopg.Connection[Any]
RESULTS = ROOT / "docs" / "results"
HISTORY = RESULTS / "gate-history.jsonl"
PROMOTIONS = RESULTS / "promotions.jsonl"
WEIGHTS = ROOT / "data" / "models" / "clf1.pt"


def lines(path: Any) -> list[dict[str, Any]]:
    return [json.loads(x) for x in path.read_text().splitlines() if x] if path.exists() else []


def gate_score(connection: Connection) -> float | None:
    """Dev named-provider recall of the deployed classifier (its stored predictions)."""
    revision = hashlib.sha256(WEIGHTS.read_bytes()).hexdigest()[:12]
    rows = connection.execute(
        "select l.fields_jsonb->>'upstream_named', e.upstream_named from label l"
        " join extraction e on e.update_uid = l.update_uid and e.model = 'distilled-bge-small'"
        " and e.prompt_version = 'clf1' and e.model_revision = %s where l.split = 'dev'"
        " and l.round = 1",
        (revision,),
    ).fetchall()
    return gates.named_recall(rows)


def best_gate() -> float | None:
    scores = [h["gate_recall"] for h in lines(HISTORY) if h.get("gate_recall") is not None]
    return max(scores) if scores else None


def record_gate(connection: Connection) -> float | None:
    now = gate_score(connection)
    with HISTORY.open("a", encoding="utf-8") as f:
        f.write(
            json.dumps({"at": datetime.now(UTC).isoformat(timespec="seconds"), "gate_recall": now})
            + "\n"
        )
    return now


def train(flags: list[str]) -> None:
    env = os.environ | {"PYTHONIOENCODING": "utf-8"}
    cmd = [sys.executable, "-m", "analysis.run_classifier", *flags]
    subprocess.run(cmd, cwd=ROOT, env=env, check=True, capture_output=True)


def retrain(connection: Connection) -> str:
    total = connection.execute(
        "select count(*) from label where split = 'weekly' and round = 1"
    ).fetchone()
    labels = int(total[0]) if total else 0
    used = max((p.get("weekly_labels", 0) for p in lines(PROMOTIONS)), default=0)
    new = labels - used
    if new < gates.MIN_NEW_LABELS:
        state.log("retrain_skipped", new_labels=new, needed=gates.MIN_NEW_LABELS)
        return f"{new} new human-checked labels; {gates.MIN_NEW_LABELS} needed"
    current = gate_score(connection)
    train(["--extra-human", "--candidate"])
    candidate = json.loads((RESULTS / "classifier-candidate.json").read_text())["dev"][
        "named_recall"
    ]
    if current is None:
        return "no gate score for the deployed model yet: run `gate` first"
    ok, why = gates.promote(current, candidate)
    if ok:
        train(["--extra-human"])  # same seed: the full run reproduces the candidate, then saves it
    entry = {
        "at": datetime.now(UTC).isoformat(timespec="seconds"),
        "weekly_labels": labels,
        "current_gate": current,
        "candidate_gate": candidate,
        "promoted": ok,
        "why": why,
    }
    with PROMOTIONS.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")
    state.log("retrain", **entry)
    if ok:
        record_gate(connection)
    return json.dumps(entry)
