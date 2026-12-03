"""Step 3.7 runner: distil the extractor into a small PyTorch classifier, check it on dev, run it
over the whole corpus.

Training labels are the v5 LLM answers on the distillation set, with the G4 fallback applied
(analysis/fallback.py). Hand-labelled sets never enter training. The encoder is the pinned
bge-small-en-v1.5 (already cached for retrieval; MiniLM-sized, 33M parameters). Dev and stratum
hand labels score it (not the sealed test: the lead froze test after G4). Corpus-wide answers go
to `extraction` under model `distilled-bge-small`, prompt_version `clf1`.

Usage: make classifier   (needs the ml group and the distillation extractions)
"""

import hashlib
import json
import os
import random
import sys
from typing import Any

import psycopg
import torch

from analysis import classifier as clf
from analysis.distill import tracked_providers
from analysis.extract import PROMPT_VERSION
from analysis.fallback import fill
from collector.load import DEFAULT_URL
from collector.probe_candidates import ROOT

ENCODER = "BAAI/bge-small-en-v1.5"
REVISION = "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a"
EPOCHS, LR, BATCH = 3, 3e-5, 32
MODEL, VERSION = "distilled-bge-small", "clf1"
WEIGHTS = ROOT / "data" / "models" / "clf1.pt"
OUT = ROOT / "docs" / "results" / "classifier.json"
CANDIDATE_OUT = ROOT / "docs" / "results" / "classifier-candidate.json"
EXTRA_HUMAN = "--extra-human" in sys.argv  # learning loop: add weekly human labels to training
CANDIDATE = "--candidate" in sys.argv  # learning loop: train and score only


def to_class(name: str, classes: list[str]) -> int:
    """A provider the classifier does not know is `unknown`; hand labels use the same rule."""
    return classes.index(name if name in classes else "unknown")


def main() -> None:
    url = os.environ.get("DATABASE_URL") or DEFAULT_URL
    classes = clf.classes(list(tracked_providers()))
    n_prov = len(classes) - 2
    device = "cuda" if torch.cuda.is_available() else "cpu"
    with psycopg.connect(url) as db:
        train = db.execute(
            "select e.upstream_named, i.service_slug, u.body from extraction e"
            " join incident_update u on u.uid = e.update_uid"
            " join incident i on i.uid = u.incident_uid where e.prompt_version = %s"
            " and e.update_uid::text = any(%s)",
            (
                PROMPT_VERSION,
                json.loads((ROOT / "data/labelling/distill.json").read_text())["items"],
            ),
        ).fetchall()
        texts = [b for _, _, b in train]
        labels = [to_class(fill(n, b, s), classes) for n, s, b in train]
        if EXTRA_HUMAN:  # the weekly human-checked labels join training; the dev gate never does
            for h, b in db.execute(
                "select l.fields_jsonb->>'upstream_named', u.body from label l"
                " join incident_update u on u.uid = l.update_uid"
                " where l.split = 'weekly' and l.round = 1"
            ):
                texts.append(b)
                labels.append(to_class(h, classes))
        held = {
            split: db.execute(
                "select l.fields_jsonb->>'upstream_named', u.body from label l"
                " join incident_update u on u.uid = l.update_uid"
                " where l.split = %s and l.round = 1",
                (split,),
            ).fetchall()
            for split in ("dev", "stratum", "tune")
        }
    random.seed(0)
    torch.manual_seed(0)
    tokenize = clf.hf_tokenizer(ENCODER, REVISION)
    model = clf.Classifier(clf.HFEncoder(ENCODER, REVISION), len(classes))
    losses = clf.fit(model, tokenize, texts, labels, EPOCHS, LR, BATCH, 0, device)
    result: dict[str, Any] = {
        "train_items": len(texts),
        "epoch_loss": losses,
        "classes": len(classes),
    }
    for split, rows in held.items():
        true = [to_class(h, classes) for h, _ in rows]
        pred = clf.predict(model, tokenize, [b for _, b in rows], device=device)
        result[split] = clf.score(true, pred, n_prov).__dict__ | {"items": len(rows)}
    dev_stratum = [(to_class(h, classes), b) for s in ("dev", "stratum") for h, b in held[s]]
    pred = clf.predict(model, tokenize, [b for _, b in dev_stratum], device=device)
    result["prefilter_recall_dev_plus_stratum"] = clf.score(
        [t for t, _ in dev_stratum], pred, n_prov
    ).flagged_recall
    if CANDIDATE:  # score only: nothing is saved or written to the corpus
        CANDIDATE_OUT.write_text(json.dumps(result, indent=2, default=float) + "\n")
        print(CANDIDATE_OUT.read_text())
        return
    WEIGHTS.parent.mkdir(parents=True, exist_ok=True)
    torch.save(model.state_dict(), WEIGHTS)
    revision = hashlib.sha256(WEIGHTS.read_bytes()).hexdigest()[:12]
    with psycopg.connect(url, autocommit=True) as db:
        uids = [
            r[0] for r in db.execute("select uid::text from incident_update where length(body) > 0")
        ]
        done = 0
        for start in range(0, len(uids), 2048):
            chunk = uids[start : start + 2048]
            rows = db.execute(
                "select uid::text, body from incident_update where uid::text = any(%s)", (chunk,)
            ).fetchall()
            pred = clf.predict(model, tokenize, [b for _, b in rows], batch=256, device=device)
            with db.cursor() as cur:
                cur.executemany(
                    "insert into extraction (update_uid, model, model_revision, prompt_version,"
                    " upstream_named) values (%s, %s, %s, %s, %s) on conflict do nothing",
                    [
                        (u, MODEL, revision, VERSION, classes[p])
                        for (u, _), p in zip(rows, pred, strict=True)
                    ],
                )
            done += len(rows)
    result |= {
        "model_revision": revision,
        "corpus_updates": done,
        "encoder": ENCODER,
        "device": device,
    }
    OUT.write_text(json.dumps(result, indent=2, default=float) + "\n")
    print(OUT.read_text())


if __name__ == "__main__":
    main()
