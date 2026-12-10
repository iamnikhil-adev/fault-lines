"""Release asset (step 4.7, PLAN 5): the trained models and the edge summary, with their hashes.

The daily workflow already publishes the derived snapshot and per-service stats (data-YYYYMMDD).
This adds what that job cannot build in CI: the models trained on the VM and the dependency map.
`python -m analysis.publish` writes data/release/manifest.json and prints the files to upload;
`make publish` uploads them to the GitHub release models-YYYYMMDD. No update text is included.
"""

import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from collector.probe_candidates import ROOT

FILES = (
    "data/models/hazard.pt",  # duration hazard net (step 4.6)
    "data/models/clf1.pt",  # distilled upstream classifier
    "docs/results/dependency_map.json",  # edge summary: edges with q-values (step 4.4)
    "docs/results/classifier.json",
)
OUT = ROOT / "data" / "release"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def manifest(root: Path = ROOT, now: datetime | None = None) -> dict[str, Any]:
    now = now or datetime.now(UTC)
    present = [root / f for f in FILES if (root / f).exists()]
    return {
        "tag": now.strftime("models-%Y%m%d"),
        "generated_at": now.isoformat(),
        "files": {p.name: {"sha256": sha256(p), "bytes": p.stat().st_size} for p in present},
        "missing": [f for f in FILES if not (root / f).exists()],
    }


def write(root: Path = ROOT, out: Path = OUT) -> dict[str, Any]:
    data = manifest(root)
    out.mkdir(parents=True, exist_ok=True)
    (out / "manifest.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return data


def stage(vm: Any) -> str:
    """Sync stage: refresh the views and the manifest; the upload itself is `make publish`."""
    for view in ("service_stats", "edge_summary"):
        vm.execute(f"refresh materialized view {view}")
    data = write()
    return f"publish: {len(data['files'])} files in {data['tag']}, missing {data['missing']}"


def main() -> None:
    data = write()
    if data["missing"]:
        sys.exit(f"missing: {data['missing']}")
    print(data["tag"])
    print(" ".join(["data/release/manifest.json", *FILES]))


if __name__ == "__main__":
    main()
