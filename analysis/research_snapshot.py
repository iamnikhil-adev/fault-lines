"""Step 7.4: the research snapshot that `make reproduce` starts from.

No source text leaves the VM: update bodies become filler of the same length (one feature is the
length), titles are blank, component names are hashed (only equality matters) and an extracted
upstream that is not a tracked service becomes "unknown". The G4 gazetteer fallback needs the real
text, so it is applied here and its result is what gets exported.

Usage: python -m analysis.research_snapshot export|load|check [DIR]   (DATABASE_URL)
`load` needs an empty, migrated database. `check` compares the regenerated result files with the
committed ones.
"""

import gzip
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import psycopg
from psycopg import sql

from analysis.extract import PROMPT_VERSION
from analysis.fallback import fill
from analysis.services_final import cleared_slugs

REVIEWS = ("docs/terms-review.md", "docs/terms-review-rest.md")
Connection = psycopg.Connection[Any]

FIRST_CHUNKS = (
    "select distinct on (c.update_uid) c.uid, c.update_uid from chunk c join ("
    " select distinct on (u.incident_uid) u.uid from incident_update u"
    " join incident i on i.uid = u.incident_uid where not i.backfilled"
    " order by u.incident_uid, u.created_at, u.uid) f on f.uid = c.update_uid"
    " where exists (select 1 from embedding e where e.chunk_uid = c.uid)"
    " order by c.update_uid, c.uid"
)
# {ok} is the list of services whose terms are cleared; nothing else is exported.
OK_INCIDENTS = "select uid from incident where service_slug = any({ok})"
OK_UPDATES = f"select uid from incident_update where incident_uid in ({OK_INCIDENTS})"
OK_CHUNKS = f"select * from ({FIRST_CHUNKS}) f where f.update_uid in ({OK_UPDATES})"
# table -> (columns, query), in load order. Embeddings are binary to keep the file small.
TABLES = {
    "service": (
        "slug, name, category, role, platform, status_url, included_at, source_status",
        "select slug, name, category, role, platform, status_url, included_at, source_status"
        " from service where slug = any({ok}) order by slug",
    ),
    "incident": (
        "uid, service_slug, external_id, title, impact, created_at, resolved_at, backfilled,"
        " ingest_mode, first_seen_at, available_at, content_hash",
        "select uid, service_slug, external_id, '', impact, created_at, resolved_at, backfilled,"
        " ingest_mode, first_seen_at, available_at, content_hash from incident"
        " where service_slug = any({ok}) order by uid",
    ),
    "incident_update": (
        "uid, incident_uid, external_id, status, body, created_at, first_seen_at, available_at,"
        " content_hash",
        "select uid, incident_uid, external_id, status, repeat('x', length(body)), created_at,"
        " first_seen_at, available_at, content_hash from incident_update"
        f" where incident_uid in ({OK_INCIDENTS}) order by uid",
    ),
    "incident_component": (
        "incident_uid, name",
        f"select incident_uid, md5(name) from incident_component"
        f" where incident_uid in ({OK_INCIDENTS}) order by 1, 2",
    ),
    "chunk": (
        "uid, update_uid, body, content_hash",
        f"select uid, update_uid, '', '' from ({OK_CHUNKS}) c",
    ),
    "embedding": (
        "chunk_uid, model_revision, vector",
        f"select e.chunk_uid, e.model_revision, e.vector from embedding e"
        f" join ({OK_CHUNKS}) c on c.uid = e.chunk_uid order by 1, 2",
    ),
    "duration_prediction": (
        "incident_uid, model_version, p10_min, p50_min, p90_min, predicted_at",
        "select incident_uid, model_version, p10_min, p50_min, p90_min, predicted_at"
        f" from duration_prediction where incident_uid in ({OK_INCIDENTS}) order by 1, 2",
    ),
}
EXTRACTION = (
    "update_uid, model, model_revision, prompt_version, upstream_named, stated_start_at, created_at"
)
BINARY = {"embedding"}
# The duration table was made with AWS (not exported) and fewer incidents, so it is compared within:
# n 1%, censored 0.5 points, C-index 0.005, log error 0.01, each coverage bin 0.02.
TOLERANCE = (0.005, 0.005, 0.01, 0.02)  # censored, C-index, log error, coverage


def file_of(table: str) -> str:
    return f"{table}.bin.gz" if table in BINARY else f"{table}.tsv.gz"


def public_name(named: str, text: str, poster: str, slugs: set[str]) -> str:
    """The extracted upstream after the fallback, never free text from the page."""
    filled = fill(named, text, poster)
    return filled if filled in slugs or filled == "none" else "unknown"


def export(connection: Connection, out: Path) -> dict[str, Any]:
    out.mkdir(parents=True, exist_ok=True)
    connection.execute("set transaction isolation level repeatable read, read only")
    cursor = connection.cursor()
    slugs = cleared_slugs(*REVIEWS)
    ok = sql.Literal(sorted(slugs)).as_string(connection)
    counts = {}
    for table, (_, query) in TABLES.items():
        options = " (format binary)" if table in BINARY else ""
        with (
            gzip.open(out / file_of(table), "wb", compresslevel=6) as handle,
            cursor.copy(f"copy ({query.replace('{ok}', ok)}) to stdout{options}") as copy,
        ):
            for block in copy:
                handle.write(block)
        counts[table] = cursor.rowcount

    rows = connection.execute(
        "select e.update_uid, e.model, e.model_revision, e.prompt_version, e.upstream_named,"
        " e.stated_start_at, e.created_at, u.body, i.service_slug from extraction e"
        " join incident_update u on u.uid = e.update_uid join incident i on i.uid = u.incident_uid"
        " where e.prompt_version = %s and i.service_slug = any(%s)"
        " order by e.update_uid, e.model_revision",
        (PROMPT_VERSION, sorted(slugs)),
    ).fetchall()
    with gzip.open(out / file_of("extraction"), "wt", encoding="utf-8", newline="\n") as text:
        for *head, named, started, created, body, poster in rows:
            values = [*head, public_name(named, body, poster, slugs), started, created]
            text.write("\t".join(r"\N" if v is None else str(v) for v in values) + "\n")
    counts["extraction"] = len(rows)

    manifest = {
        "schema": 1,
        "rows": counts,
        "sha256": {
            p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(out.glob("*.gz"))
        },
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def load(connection: Connection, source: Path) -> dict[str, int]:
    manifest = json.loads((source / "manifest.json").read_text(encoding="utf-8"))
    for name, expected in manifest["sha256"].items():
        if hashlib.sha256((source / name).read_bytes()).hexdigest() != expected:
            raise SystemExit(f"{name}: checksum does not match the manifest")
    if connection.execute("select exists (select 1 from service)").fetchone() != (False,):
        raise SystemExit("refusing to load into a database that already holds data")
    cursor = connection.cursor()
    order = [*TABLES, "extraction"]
    for table in order:
        columns = EXTRACTION if table == "extraction" else TABLES[table][0]
        options = " (format binary)" if table in BINARY else ""
        with (
            gzip.open(source / file_of(table), "rb") as handle,
            cursor.copy(f"copy {table} ({columns}) from stdin{options}") as copy,
        ):
            while block := handle.read(1 << 20):
                copy.write(block)
    return {t: manifest["rows"][t] for t in order}


def figures(name: str, text: str) -> Any:
    """What must match: release ids and run dates differ on every run."""
    if name.endswith(".md"):
        start = text.index("## Duration models")
        rows = {}
        part = ""
        for line in text[start:].split("\n## ")[0].splitlines():
            if line.startswith("### "):
                part = line[4:]
            cells = [c.strip() for c in line.strip("|").split("|")]
            if line[:1] == "|" and len(cells) == 6 and cells[1].isdigit():
                n, censored, c_index, error, bins = cells[1:]
                rows[f"{part} {cells[0]}"] = (
                    int(n),
                    float(censored.rstrip("%")) / 100,
                    float(c_index),
                    float(error),
                    [float(b) for b in bins.split(",")],
                )
        return rows
    data = json.loads(text)
    data.pop("release_id", None)
    return data


def same(name: str, committed: Any, found: Any) -> bool:
    """Exact, except the duration table (see TOLERANCE)."""
    if not name.endswith(".md"):
        return bool(committed == found)
    if committed.keys() != found.keys() or not committed:
        return False
    for key, (n, *metrics, bins) in committed.items():
        other_n, *other, other_bins = found[key]
        pairs = list(zip(metrics, other, TOLERANCE[:3], strict=True))
        pairs += [(a, b, TOLERANCE[3]) for a, b in zip(bins, other_bins, strict=True)]
        if abs(other_n - n) > 0.01 * n or any(abs(a - b) > t + 1e-9 for a, b, t in pairs):
            return False
    return True


def check() -> list[str]:
    """Regenerated result files that differ from the committed ones."""
    files = (
        "docs/results/window.json",
        "docs/results/dependency_map.json",
        "docs/results/g3-full.json",
        "docs/results/prospective.json",
        "docs/results-draft.md",
    )
    different = []
    for name in files:
        committed = subprocess.run(
            ["git", "show", f"HEAD:{name}"],
            capture_output=True,
            check=True,
            encoding="utf-8",
        ).stdout
        found = Path(name).read_text(encoding="utf-8")
        if not same(name, figures(name, committed), figures(name, found)):
            different.append(name)
    return different


def main() -> None:
    action = sys.argv[1]
    if action == "check":
        different = check()
        print("differs from the committed figures:" if different else "all figures match")
        print("\n".join(different))
        sys.exit(1 if different else 0)
    folder = Path(sys.argv[2])
    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        if action == "export":
            print(json.dumps(export(connection, folder)["rows"], indent=2))
        elif action == "load":
            print(json.dumps(load(connection, folder), indent=2))
        else:
            sys.exit(f"unknown action {action}")


if __name__ == "__main__":
    main()
