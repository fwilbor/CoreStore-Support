"""
CoreStore Support: database security tests.

Runs every migration against a temporary local
Postgres and checks the row-level security rules
for real: tenant isolation, role permissions,
column-level limits and knowledge versioning.

Needs the Postgres command-line tools (initdb,
pg_ctl, psql) on PATH. The tests are skipped when
they are missing. Nothing touches Supabase.

    python -m pytest test_database_security.py -v
"""

import os
import shutil
import socket
import subprocess

from pathlib import Path

import pytest


BACKEND_DIR = Path(__file__).resolve().parent

MIGRATIONS_DIR = BACKEND_DIR / "migrations"

TESTS_DIR = MIGRATIONS_DIR / "tests"

REQUIRED_TOOLS = ("initdb", "pg_ctl", "psql")

pytestmark = pytest.mark.skipif(
    not all(shutil.which(tool) for tool in REQUIRED_TOOLS),
    reason="Postgres command-line tools are not installed."
)


def free_port() -> int:

    with socket.socket() as probe:

        probe.bind(("127.0.0.1", 0))

        return probe.getsockname()[1]


def run(*command: str) -> subprocess.CompletedProcess:

    # A fixed locale: without one, Postgres refuses
    # to start on macOS.
    return subprocess.run(
        command,
        capture_output=True,
        text=True,
        timeout=120,
        env={**os.environ, "LC_ALL": "C"}
    )


@pytest.fixture(scope="module")
def psql(tmp_path_factory):
    """Start a throwaway Postgres; return a psql runner."""

    data_dir = tmp_path_factory.mktemp("postgres") / "data"

    port = free_port()

    created = run(
        "initdb", "-D", str(data_dir),
        "-U", "postgres", "-A", "trust",
        "-E", "UTF8", "--locale=C"
    )

    assert created.returncode == 0, created.stderr

    # TCP on localhost only: socket paths in temporary
    # directories can exceed the operating system limit.
    started = run(
        "pg_ctl", "-D", str(data_dir), "-w", "-t", "60",
        "-l", str(data_dir / "server.log"),
        "-o", (
            f"-p {port} -c listen_addresses=127.0.0.1 "
            "-c unix_socket_directories=''"
        ),
        "start"
    )

    assert started.returncode == 0, started.stderr

    def execute(sql_file: Path) -> subprocess.CompletedProcess:

        return run(
            "psql", "-h", "127.0.0.1", "-p", str(port),
            "-U", "postgres", "-d", "postgres",
            "-v", "ON_ERROR_STOP=1", "-X", "-q",
            "-f", str(sql_file)
        )

    try:

        yield execute

    finally:

        run("pg_ctl", "-D", str(data_dir), "-m", "immediate", "stop")


def migration_files() -> list[Path]:

    return sorted(MIGRATIONS_DIR.glob("[0-9][0-9][0-9]_*.sql"))


def test_migrations_and_security_rules(psql):

    stub = psql(TESTS_DIR / "supabase_stub.sql")

    assert stub.returncode == 0, stub.stderr

    migrations = migration_files()

    assert len(migrations) >= 10

    # Every migration applies cleanly, in order.
    for migration in migrations:

        applied = psql(migration)

        assert applied.returncode == 0, (
            f"{migration.name} failed:\n{applied.stderr}"
        )

    checks = psql(TESTS_DIR / "security_checks.sql")

    assert checks.returncode == 0, checks.stderr

    assert "ALL DATABASE SECURITY CHECKS PASSED" in checks.stdout

    assert "FAILED" not in checks.stderr
