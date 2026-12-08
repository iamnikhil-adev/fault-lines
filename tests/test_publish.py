import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

from analysis import publish


def test_manifest_hashes_present_files_and_names_missing_ones(tmp_path: Path) -> None:
    (tmp_path / "data/models").mkdir(parents=True)
    (tmp_path / "data/models/hazard.pt").write_bytes(b"weights")
    data = publish.manifest(tmp_path, datetime(2026, 12, 8, tzinfo=UTC))
    assert data["tag"] == "models-20261208"
    assert data["files"]["hazard.pt"] == {
        "sha256": hashlib.sha256(b"weights").hexdigest(),
        "bytes": 7,
    }
    assert "data/models/clf1.pt" in data["missing"]
    publish.write(tmp_path, tmp_path / "out")
    assert json.loads((tmp_path / "out/manifest.json").read_text())["files"]["hazard.pt"]
