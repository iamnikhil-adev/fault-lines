"""G5: local LLM throughput (updates/minute) on 200 synthetic status updates.

Starts its own `ollama serve` once per parallelism level, so close any other Ollama server on
the port first. Measures speed and JSON validity only; extraction accuracy is G4.
"""

import json
import os
import random
import subprocess
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

MODEL = "qwen3:8b"
HOST = "127.0.0.1:11435"
N = 200
PARALLEL = (1, 4, 8)
NUM_CTX = 2048
SCHEMA = {
    "type": "object",
    "properties": {
        "upstream_named": {"type": "string"},
        "stated_start_at": {"type": ["string", "null"]},
    },
    "required": ["upstream_named", "stated_start_at"],
}
SYSTEM = (
    "Read one status-page update. upstream_named: the third-party provider the update blames or "
    "names as involved, 'unknown' if one is implied but not named, 'none' otherwise. "
    "stated_start_at: the start time the text states, or null."
)


def synthetic_updates(n: int) -> list[str]:
    rng = random.Random(20261201)
    states = ["Investigating", "Identified", "Monitoring", "Resolved"]
    symptoms = ["elevated error rates", "delayed webhooks", "failed logins", "slow API responses"]
    areas = ["the dashboard", "the public API", "background jobs", "the EU region"]
    causes = [
        "",
        " This is caused by an outage at our CDN provider Fastly.",
        " We are seeing network errors in AWS us-east-1.",
        " An upstream provider is experiencing issues.",
        " A recent deploy on our side introduced the problem and is being rolled back.",
        " Cloudflare has confirmed an incident affecting some of our traffic.",
    ]
    updates = []
    for _ in range(n):
        start = f"{rng.randrange(24):02d}:{rng.randrange(60):02d} UTC"
        text = (
            f"{rng.choice(states)} - Since {start} some customers have seen "
            f"{rng.choice(symptoms)} on {rng.choice(areas)}.{rng.choice(causes)}"
        )
        text += " We will post another update as soon as we have more information." * rng.randrange(
            4
        )
        updates.append(text)
    return updates


def call(path: str, body: dict | None = None) -> dict:
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(f"http://{HOST}{path}", data, {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as resp:
        return json.load(resp)


def extract(text: str) -> tuple[bool, int]:
    reply = call(
        "/api/chat",
        {
            "model": MODEL,
            "messages": [
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": text},
            ],
            "format": SCHEMA,
            "think": False,
            "stream": False,
            "options": {"temperature": 0, "seed": 0, "num_ctx": NUM_CTX, "num_predict": 128},
        },
    )
    try:
        parsed = json.loads(reply["message"]["content"])
        valid = isinstance(parsed.get("upstream_named"), str) and "stated_start_at" in parsed
    except json.JSONDecodeError:
        valid = False
    return valid, reply.get("eval_count", 0)


def bench(parallel: int, updates: list[str]) -> dict:
    env = os.environ | {"OLLAMA_HOST": HOST, "OLLAMA_NUM_PARALLEL": str(parallel)}
    server = subprocess.Popen(
        ["ollama", "serve"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    try:
        for _ in range(60):
            try:
                call("/api/version")
                break
            except OSError:
                time.sleep(0.5)
        assert server.poll() is None, "ollama serve exited (port in use?)"
        extract(updates[0])  # load the model before timing
        start = time.perf_counter()
        with ThreadPoolExecutor(parallel) as pool:
            results = list(pool.map(extract, updates))
        seconds = time.perf_counter() - start
        loaded = call("/api/ps")["models"][0]
        return {
            "parallel": parallel,
            "seconds": round(seconds, 1),
            "updates_per_minute": round(len(updates) / seconds * 60, 1),
            "output_tokens": sum(tokens for _, tokens in results),
            "valid_json": sum(valid for valid, _ in results),
            "share_on_gpu": round(loaded["size_vram"] / loaded["size"], 3),
        }
    finally:
        server.terminate()
        server.wait(30)


def main() -> None:
    updates = synthetic_updates(N)
    runs = []
    for parallel in PARALLEL:
        runs.append(bench(parallel, updates))
        print(runs[-1], flush=True)
    env = os.environ | {"OLLAMA_HOST": HOST}
    server = subprocess.Popen(
        ["ollama", "serve"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    try:
        time.sleep(3)
        tag = next(m for m in call("/api/tags")["models"] if m["name"] == MODEL)
        show = call("/api/show", {"model": MODEL})
        version = call("/api/version")["version"]
    finally:
        server.terminate()
        server.wait(30)
    result = {
        "model": MODEL,
        "digest": tag["digest"],
        "quantization": show["details"]["quantization_level"],
        "licence_first_lines": " ".join(show.get("license", "").split())[:120],
        "ollama": version,
        "updates": N,
        "num_ctx": NUM_CTX,
        "runs": runs,
    }
    out = Path(__file__).parents[1] / "docs" / "results" / "g5_llm.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
