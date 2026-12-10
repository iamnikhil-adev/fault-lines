# Fault Lines: one-page write-up

**Question.** When a cloud service's status page reports an incident, which other providers does it
depend on, and how long will the incident last? Fault Lines collects public status pages, reads
what each update says about upstream causes, maps which services fail together, and predicts how
long an open incident will run. The site is https://fault-lines-eight.vercel.app.

**Data.** About 440,000 status-page updates from the tracked services (2017 to 2026), collected
politely (robots.txt, at most one request a second per host) by an hourly Appwrite collector with a
Cloudflare Worker as backup, mirrored into a local Postgres for analysis by `make sync`.

**What worked.**
- *Duration.* A discrete-time hazard network on first-update features and text embeddings beats
  both baselines on the 2025-onward test split: C-index 0.647 against 0.635 (XGBoost AFT) and
  0.610 (the provider's own median), with 80% intervals that hold their coverage (0.74 to 0.79 by
  bin). Open incidents are scored at each sync with the remaining time given how long they have
  already run.
- *Co-failure map.* A week-shift null with one Benjamini-Hochberg pass over 6,188 service pairs
  keeps 65 edges; on shifted (null) series it rejects none. Of 20 edges checked by hand (on the
  earlier 42-edge map), 4 are
  documented dependencies and 6 share an owner; 8 have no public explanation.

**What did not.**
- *Upstream extraction (gate G4) failed.* The preregistered bar was 80% recall of the named
  upstream on the sealed test set. The local LLM (qwen3:8b, prompt v5) recovered 84 of 109 = 77.1%
  (precision 95.5%), after scoring 90.4% on dev: the dev set flattered it. The test set was scored
  once and is now frozen. The project ships on the plan's fallback (gazetteer fill-in for the
  model's misses), and every downstream figure that uses extraction says so.
- *Retrieval is weak.* Recall@5 of 35.3% (24 of 68) on the checked question set, with 18 of 64
  answers citing a gold update; the assistant abstained on all 20 unanswerable questions, and 32 of
  36 sampled answers were marked faithful. 12 of 80 answerable questions were dropped at checking.
  The question check and the faithfulness marks were AI-assisted, not independent human checks.

**Since then.** A weekly learning loop: Gemini (free tier) pre-labels new updates, with Groq as a
fallback; the builder labels 20 of them blind each week; the loop halts itself if the error rate
passes 30% or the gate score falls, and a retrained classifier replaces the current one only if it
scores at least as well on the frozen gate (currently 92.3% dev recall).

**Limits.** Status pages describe what providers choose to say; a missing upstream mention is not
evidence of independence. Co-failure is not dependency. The prospective duration test is small and
weak: of 21 incidents scored live (12-03 to 12-05) and resolved since, the 80% interval held 67%,
and the p50 overestimated the remaining time (median error 2,400 minutes). Every figure, with its command and output: [results/SOURCES.md](results/SOURCES.md).
