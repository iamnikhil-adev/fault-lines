# Blockers (what, tried, needed)

## 2026-12-01

### 0.2 Accounts: waiting for H1
- What: GitHub repos, Neon, Cloudflare, Vercel, tokens.
- Tried: nothing; human-only step.
- Needed: `h1-h2.md`.

  properly.

### 1.4 Pilot backfill, 1.5 labelling tool, 1.6 G3 run: waiting for 0.3
- All need Postgres in the VM. The 1.6 code and its synthetic tests are done.

### 1.9 G10 Worker test: waiting for H1 and H4


### 1.4 also needs two answers before the bulk fetch
- Crawler user agent wording (H1 question 3). A4 requires the string in `.env.example`, which
  still has `<user>`.
- Terms of use: PLAN 3.5 says robots.txt and terms are checked per host. Only robots.txt has been
  checked. Needed: the builder reviews the pilot hosts' terms, or says how to handle them.

### 2.7 scheduled task: waiting for H5
- Needed: the builder's OK to create the Windows task `FaultLinesNightly` (daily 03:00, runs `wsl.exe -d Ubuntu -- /mnt/c/Users/Nikhil/Desktop/Projects/FaultLines/infra/nightly.sh`). Everything else in 2.7 is done.
