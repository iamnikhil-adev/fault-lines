"""Package the Appwrite collector function: main.py plus a slim services.json, as a tar.gz.

Usage: python appwrite/package.py > code.b64     (base64 of the archive, for the deployment API)
       python appwrite/package.py --out code.tar.gz   (the archive itself, for the Appwrite CLI)
"""

import base64
import io
import json
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def build() -> bytes:
    services = json.loads((ROOT / "worker/src/services.json").read_text(encoding="utf-8"))
    slim = [{"slug": s["slug"], "url": s["url"]} for s in services]
    files = {
        "main.py": (ROOT / "appwrite/collector/main.py").read_bytes(),
        "services.json": json.dumps(slim, separators=(",", ":")).encode(),
        "neon.py": (ROOT / "appwrite/collector/neon.py").read_bytes(),
        "normalise.py": (ROOT / "collector/normalise.py").read_bytes(),  # used only with Neon on
        "requirements.txt": b"pydantic>=2.11,<3",
    }
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mtime = 0  # the same input gives the same archive
            archive.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


if __name__ == "__main__":
    archive = build()
    if "--out" in sys.argv:
        Path(sys.argv[sys.argv.index("--out") + 1]).write_bytes(archive)
    else:
        print(base64.b64encode(archive).decode())
