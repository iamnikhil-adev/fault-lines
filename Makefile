# Entry points. Run inside WSL2 Ubuntu.
# The venv lives on the Linux filesystem: /mnt/c is too slow for torch.
export UV_PROJECT_ENVIRONMENT ?= $(HOME)/.venvs/faultlines
# uv installs to ~/.local/bin, which a non-login `wsl -- make ...` shell does not have on PATH.
export PATH := $(HOME)/.local/bin:$(PATH)
UV_RUN = uv run --locked

.PHONY: assistant-data prospective publish loop-ready loop-prelabel loop-sample loop-report loop-gate loop-retrain loop-models loop-resume rag-eval map classifier window events g3-full services g4 distill distill-work setup check lint types test migrate test-db backfill load neon-seed snapshot-research reproduce reproduce-here jobs-status g2 label g3 sync backup restore-test chunks embed assistant samples

setup:
	uv sync --locked
	$(UV_RUN) pre-commit install

check: lint types test

lint:
	$(UV_RUN) ruff check .
	$(UV_RUN) ruff format --check .

types:
	$(UV_RUN) mypy

test:
	$(UV_RUN) pytest -q

# Apply migrations to DATABASE_URL (the VM database by default).
MIGRATIONS = -d infra/migrations/shared -d infra/migrations/vm
DATABASE_URL ?= postgres:///faultlines?host=/var/run/postgresql
migrate:
	DATABASE_URL="$(DATABASE_URL)" dbmate --no-dump-schema $(MIGRATIONS) up

# Drops and recreates the scratch database named in SCRATCH_URL.
SCRATCH_URL ?= postgres:///faultlines_scratch?host=/var/run/postgresql
test-db:
	DATABASE_URL="$(SCRATCH_URL)" bash infra/test_migrations.sh

# Bulk fetch (steps 1.4 and 2.4). Needs .env with the agreed USER_AGENT.
ARGS ?= --pilot
backfill:
	$(UV_RUN) --env-file .env python -m collector.backfill $(ARGS)

load:
	DATABASE_URL="$(DATABASE_URL)" $(UV_RUN) python -m collector.load

neon-seed:
	DATABASE_URL="$(DATABASE_URL)" $(UV_RUN) --env-file .env python -m infra.neon_seed $(ARGS)

# Step 7.4. SNAPSHOT is the folder holding the downloaded research snapshot.
SNAPSHOT ?= data/research
REPRO_URL = postgres:///faultlines_repro?host=/var/run/postgresql

snapshot-research:
	DATABASE_URL="$(DATABASE_URL)" $(UV_RUN) python -m analysis.research_snapshot export $(SNAPSHOT)

# Runs in a throwaway clone (committed code) so your results and hazard.pt are never overwritten.
reproduce:
	test -f $(SNAPSHOT)/manifest.json
	d=$$(mktemp -d) && git clone -q . "$$d" && echo "working in $$d" && \
	  $(MAKE) -C "$$d" reproduce-here SNAPSHOT="$(abspath $(SNAPSHOT))"

# Overwrites docs/results and data/models, and recreates the faultlines_repro database.
reproduce-here:
	dbmate --url "$(REPRO_URL)" drop
	dbmate --url "$(REPRO_URL)" --no-dump-schema $(MIGRATIONS) up
	DATABASE_URL="$(REPRO_URL)" $(UV_RUN) python -m analysis.research_snapshot load $(SNAPSHOT)
	DATABASE_URL="$(REPRO_URL)" $(UV_RUN) python -m analysis.run_map
	DATABASE_URL="$(REPRO_URL)" $(UV_RUN) --group ml python -m analysis.run_models
	psql "$(REPRO_URL)" -qc "delete from duration_prediction p using incident i where i.uid = p.incident_uid and i.resolved_at > '2026-12-08T18:00Z'"
	DATABASE_URL="$(REPRO_URL)" $(UV_RUN) python -m analysis.prospective
# G3 and the window were run once, on the service list (and extractions) of 12-03.
	git show 13da442:data/services.csv > data/services.csv
	DATABASE_URL="$(REPRO_URL)" $(UV_RUN) python -m analysis.g3 --full
	psql "$(REPRO_URL)" -qc "delete from extraction where created_at > '2026-12-03T15:31:34Z'"
	git show 9a0c18a:data/services.csv > data/services.csv
	DATABASE_URL="$(REPRO_URL)" $(UV_RUN) python -m analysis.run_deps
	$(UV_RUN) python -m analysis.research_snapshot check

# Older Google Cloud incidents from the public incident pages (step 2.4); then `make load`.
gcp-history:
	$(UV_RUN) python -m collector.gcp_html fetch
	$(UV_RUN) python -m collector.gcp_html build

jobs-status:
	DATABASE_URL="$(DATABASE_URL)" $(UV_RUN) python -m analysis.jobs status

# G2 queue (once), then the localhost labelling tool, then the G3 test.
g2:
	DATABASE_URL="$(DATABASE_URL)" $(UV_RUN) python -m tools.labeller.g2

QUEUE ?= g2
label:
	DATABASE_URL="$(DATABASE_URL)" $(UV_RUN) python -m tools.labeller.app $(QUEUE)

g3:
	DATABASE_URL="$(DATABASE_URL)" $(UV_RUN) python -m analysis.g3

# The same pre-registered test on the final service list (after step 2.1 and the full load).
g3-full:
	DATABASE_URL="$(DATABASE_URL)" $(UV_RUN) python -m analysis.g3 --full

# Pull from Neon, run the later stages, write a release (step 2.7). Needs NEON_READONLY_URL.
sync:
	DATABASE_URL="$(DATABASE_URL)" $(UV_RUN) python -m analysis.sync

# Prospective duration test (step 7.2): live predictions against how the incidents ended.
prospective:
	DATABASE_URL="$(DATABASE_URL)" $(UV_RUN) python -m analysis.prospective

# Release asset with the models and the edge summary (step 4.7); needs gh logged in.
publish:
	mkdir -p data/release && $(UV_RUN) python -m analysis.publish > data/release/files.txt
	tag=$$(head -1 data/release/files.txt); gh release view "$$tag" >/dev/null 2>&1 || gh release create "$$tag" --title "Models and edges $$tag" --notes "sha256 of every file in manifest.json"; gh release upload "$$tag" $$(tail -1 data/release/files.txt) --clobber

# Nightly dump plus the encrypted offsite copy (step 2.8), and the restore test.
backup:
	bash infra/backup.sh

restore-test:
	bash infra/restore_test.sh

# Chunks, then embeddings on the GPU through the job queue (step 5.1). Needs `uv sync --group ml`.
chunks:
	DATABASE_URL="$(DATABASE_URL)" $(UV_RUN) python -c "import os, psycopg; from rag.chunk import build_chunks; c = psycopg.connect(os.environ['DATABASE_URL'], autocommit=True); print(build_chunks(c), 'chunks added')"

embed: chunks
	DATABASE_URL="$(DATABASE_URL)" uv run --locked --group ml python -m rag.run_embed

# Duration models (step 4.5): provider median, XGBoost AFT, hazard net; writes docs/results-draft.md.
models:
	DATABASE_URL="$(DATABASE_URL)" uv run --locked --group ml python -m analysis.run_models

# Event clustering and shock bins on the loaded data (step 4.1); writes docs/results/events.json.
events:
	DATABASE_URL="$(DATABASE_URL)" $(UV_RUN) python -m analysis.run_events

# Window choice by AUC of stated pairs (step 4.2); needs extractions (steps 3.5 to 3.7).
window:
	DATABASE_URL="$(DATABASE_URL)" $(UV_RUN) python -m analysis.run_deps

# Final service list and aliases (step 2.1), after the full load; commit the two CSVs afterwards.
services:
	DATABASE_URL="$(DATABASE_URL)" $(UV_RUN) python -m analysis.services_final

# G4 (step 3.5): the local LLM against the hand-labelled dev set; needs round-1 dev labels.
g4:
	DATABASE_URL="$(DATABASE_URL)" $(UV_RUN) python -m analysis.g4 extract
	DATABASE_URL="$(DATABASE_URL)" $(UV_RUN) python -m analysis.g4

# Distillation set (step 3.6): `make distill` picks and enqueues it (needs step 3.2 drawn first),
# `make distill-work` runs the queued extractions with the local model (`ollama serve` running).
distill:
	DATABASE_URL="$(DATABASE_URL)" $(UV_RUN) python -m analysis.distill select

distill-work:
	DATABASE_URL="$(DATABASE_URL)" $(UV_RUN) python -m analysis.distill work

# Local cited assistant (step 5.3). Needs `ollama serve` running; QUESTION="..." for one question.
QUESTION ?=
assistant:
	DATABASE_URL="$(DATABASE_URL)" uv run --locked --group ml python -m rag.ask $(QUESTION)

# Step 5.5: keyword index and draft curated answers (git-ignored; answers need `ollama serve`).
assistant-data:
	DATABASE_URL="$(DATABASE_URL)" uv run --locked python -m analysis.assistant_data index data/search-index.json
	DATABASE_URL="$(DATABASE_URL)" uv run --locked --group ml python -m analysis.assistant_data curated data/curated-answers.json

# Seeded label samples (step 3.2). Run once, after the service list and data are final.
samples:
	DATABASE_URL="$(DATABASE_URL)" $(UV_RUN) python -m analysis.samples

# Distilled classifier (step 3.7): train on the distillation labels, check on dev, run over the corpus.
classifier:
	DATABASE_URL="$(DATABASE_URL)" uv run --locked --group ml python -m analysis.run_classifier

# Dependency map (step 4.3) at the frozen window; writes dependency_edge.
map:
	DATABASE_URL="$(DATABASE_URL)" $(UV_RUN) python -m analysis.run_map

# Retrieval recall@5 on the drafted eval set (step 5.2); the gold ids are unverified (H8).
rag-eval:
	DATABASE_URL="$(DATABASE_URL)" uv run --locked --group ml python -m rag.run_eval

# Learning loop (docs/decisions.md 2026-12-03). Keys: GEMINI_API_KEY, GROQ_API_KEY, XAI_API_KEY from the environment, else .env.
loop-ready:
	$(UV_RUN) python -m analysis.learning ready
loop-prelabel:
	DATABASE_URL="$(DATABASE_URL)" $(UV_RUN) python -m analysis.learning prelabel
loop-sample:
	DATABASE_URL="$(DATABASE_URL)" $(UV_RUN) python -m analysis.learning sample
loop-report:
	DATABASE_URL="$(DATABASE_URL)" $(UV_RUN) python -m analysis.learning report $(WEEK)
loop-gate:
	DATABASE_URL="$(DATABASE_URL)" $(UV_RUN) python -m analysis.learning gate
loop-retrain:
	DATABASE_URL="$(DATABASE_URL)" $(UV_RUN) --group ml python -m analysis.learning retrain
loop-models:
	$(UV_RUN) python -m analysis.learning models
loop-resume:
	$(UV_RUN) python -m analysis.learning resume
