"""Step 2.2 (Neon part): create the collector and readonly roles, apply the shared migrations,
and fill NEON_COLLECTOR_URL, NEON_READONLY_URL and DATABASE_URL in .env. Idempotent.

Usage: python infra/neon_setup.py   (reads NEON_URL from .env; prints no secret)
Only infra/migrations/shared is applied: the VM-only tables stay out of Neon (PLAN 6.1).
"""

import os
import re
import secrets
import subprocess
from pathlib import Path
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit

import psycopg

ROOT = Path(__file__).parents[1]
ENV = ROOT / ".env"
LOCAL_URL = "postgresql:///faultlines?host=/var/run/postgresql"
ROLES = ("collector", "readonly")


def read_env() -> dict[str, str]:
    values = {}
    for line in ENV.read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def set_env(key: str, value: str) -> None:
    """Replace one KEY= line in place; every other line is kept byte for byte."""
    text = ENV.read_text(encoding="utf-8")
    line = f"{key}={value}"
    if re.search(rf"^{key}=.*$", text, flags=re.M):
        text = re.sub(rf"^{key}=.*$", lambda _: line, text, flags=re.M)
    else:
        text += f"\n{line}\n"
    ENV.write_text(text, encoding="utf-8", newline="\n")


def role_url(base: str, role: str, password: str) -> str:
    parts = urlsplit(base)
    host = parts.hostname or ""
    return urlunsplit(parts._replace(netloc=f"{role}:{quote(password, safe='')}@{host}"))


def without_channel_binding(url: str) -> str:
    parts = urlsplit(url)
    query = urlencode([(k, v) for k, v in parse_qsl(parts.query) if k != "channel_binding"])
    return urlunsplit(parts._replace(query=query))


def main() -> None:
    env = read_env()
    owner = env["NEON_URL"]
    passwords: dict[str, str] = {}
    with psycopg.connect(owner, autocommit=True) as connection:
        for role in ROLES:
            if connection.execute("select 1 from pg_roles where rolname = %s", (role,)).fetchone():
                continue
            passwords[role] = secrets.token_urlsafe(24)
            # CREATE ROLE takes no parameters; token_urlsafe holds only letters, digits, "-", "_"
            sql = f"create role {role} login password '{passwords[role]}'"
            connection.execute(sql)  # type: ignore[call-overload]
    # roles first: the migration grants are skipped for roles that do not exist yet
    subprocess.run(
        ["dbmate", "--no-dump-schema", "-d", str(ROOT / "infra/migrations/shared"), "up"],
        env=os.environ
        | {
            "DATABASE_URL": without_channel_binding(owner),
            "PATH": f"{Path.home()}/.local/bin:{os.environ['PATH']}",  # where dbmate may live
        },
        check=True,
    )
    for role, key in (("collector", "NEON_COLLECTOR_URL"), ("readonly", "NEON_READONLY_URL")):
        if role in passwords:
            set_env(key, role_url(owner, role, passwords[role]))
        elif not env.get(key):
            raise SystemExit(f"role {role} already exists but {key} is empty: reset its password")
    if not env.get("DATABASE_URL"):
        set_env("DATABASE_URL", LOCAL_URL)

    env = read_env()
    with psycopg.connect(env["NEON_COLLECTOR_URL"]) as connection:
        checks = connection.execute(
            "select has_table_privilege('incident', 'insert'),"
            " has_table_privilege('incident', 'delete'),"
            " has_table_privilege('service', 'delete'),"
            " has_table_privilege('release', 'insert')"
        ).fetchone()
        print("collector insert/delete incident, delete service, insert release:", checks)
    with psycopg.connect(env["NEON_READONLY_URL"]) as connection:
        checks = connection.execute(
            "select has_table_privilege('incident', 'select'),"
            " has_table_privilege('incident', 'insert')"
        ).fetchone()
        print("readonly select/insert incident:", checks)
        tables = connection.execute(
            "select count(*) from pg_tables where schemaname = 'public'"
        ).fetchone()
        print("tables in Neon public schema:", tables)


if __name__ == "__main__":
    main()
