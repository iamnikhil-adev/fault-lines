# infra

## Provision the VM (WSL2 Ubuntu)

From an Ubuntu terminal, in the project root:

```bash
sudo bash infra/provision.sh   # first run installs everything
sudo bash infra/provision.sh   # second run must end with "changes: 0"
```

It installs PostgreSQL 16 + pgvector (PGDG repository), Redis (127.0.0.1, 512 MB, `allkeys-lru`),
uv, Node LTS, dbmate, Terraform, gitleaks and age. Downloaded binaries are pinned and
checksum-verified (versions at the top of the script).

Database: `faultlines`, owned by your Linux user (peer auth over the local socket). Roles
`collector`, `analysis`, `readonly` get random passwords, written to
`~/.config/faultlines/db.env` (mode 600, outside the repository). Table grants for `collector`
and `analysis` arrive with the migrations.

Check:

```bash
psql -d faultlines -c "select extversion from pg_extension where extname='vector'"
redis-cli ping
nvidia-smi
```
