# Blockers (what, tried, needed)

## 2026-12-01

### 0.2 Accounts: waiting for H1
- What: GitHub repos, Neon, Cloudflare, Vercel, tokens.
- Tried: nothing; human-only step.
- Needed: `h1-h2.md`.

### 0.3 VM provisioning: waiting for H2
- What: `sudo` in the WSL distro asks for a password, which the agent must not enter. The agent
  also did not use `wsl -u root` to get around the prompt.
- Tried: `infra/provision.sh` run twice as root in a throwaway `ubuntu:26.04` container: second
  run `changes: 0`, pgvector 0.8.7, `redis-cli ping` PONG. The container has no GPU and no
  systemd, so this does not satisfy the step's checks.
- Needed: the human runs the script twice (`h1-h2.md`), then the agent runs the four checks.

### 0.4 CI: waiting for H1
- `make check` is green locally. "CI green on GitHub" needs the repository.
- `make` was unpacked from the Ubuntu package into `~/.local` (no root); provisioning installs it
  properly.

### 1.4 Pilot backfill, 1.5 labelling tool, 1.6 G3 run: waiting for 0.3
- All need Postgres in the VM. The 1.6 code and its synthetic tests are done.

### 1.9 G10 Worker test: waiting for H1 and H4
