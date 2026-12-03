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

    # For tests that need the database's address.
    execute.port = port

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

    assert len(migrations) >= 14

    # Every migration applies cleanly, in order. A
    # migration that rewrites existing rows can have
    # a before_NNN.sql (rows as they were) and an
    # after_NNN.sql (what became of them).
    for migration in migrations:

        number = migration.name[:3]

        for moment in ("before", None, "after"):

            script = (
                migration if moment is None
                else TESTS_DIR / f"{moment}_{number}.sql"
            )

            if not script.exists():
                continue

            applied = psql(script)

            assert applied.returncode == 0, (
                f"{script.name} failed:\n{applied.stderr}"
            )

    checks = psql(TESTS_DIR / "security_checks.sql")

    assert checks.returncode == 0, checks.stderr

    assert "ALL DATABASE SECURITY CHECKS PASSED" in checks.stdout

    assert "FAILED" not in checks.stderr


# =========================================
# AT-28: A BACKUP CAN BE RESTORED
# =========================================
# The database built above, with its test records,
# is backed up and restored into a second throwaway
# Postgres by restore_drill.py.

RESTORE_TOOLS = ("pg_dump", "pg_restore")

needs_restore_tools = pytest.mark.skipif(
    not all(shutil.which(tool) for tool in RESTORE_TOOLS),
    reason="pg_dump and pg_restore are not installed."
)


@needs_restore_tools
def test_backup_restores_into_a_throwaway_database(psql, tmp_path):

    import restore_drill

    source = f"postgresql://postgres@127.0.0.1:{psql.port}/postgres"

    report = restore_drill.drill(
        source_address=source,
        folder=tmp_path / "backup"
    )

    assert report.passed, report.text()

    assert report.tables >= 20

    assert report.rows > 0

    assert any("same number of rows" in finding for finding in report.findings)

    assert any("Row-level security is on" in finding for finding in report.findings)

    # The same backup restores again later, from the folder alone.
    again = restore_drill.drill(folder=tmp_path / "backup")

    assert again.passed, again.text()

    assert (again.tables, again.rows) == (report.tables, report.rows)

    # The backup holds customer details: owner-only.
    assert (tmp_path / "backup" / "public.dump").stat().st_mode & 0o077 == 0


@needs_restore_tools
def test_restore_drill_notices_missing_rows(psql, tmp_path):

    import restore_drill

    source = f"postgresql://postgres@127.0.0.1:{psql.port}/postgres"

    folder = tmp_path / "backup"

    restore_drill.take_backup(
        restore_drill.connection_settings(source), folder
    )

    # As if the source had held one more business
    # than the backup gives back.
    counts = restore_drill.saved_counts(folder)

    counts["businesses"] += 1

    report = restore_drill.Report()

    restore_drill.restore_and_check(folder, counts, report)

    assert not report.passed

    assert "businesses" in report.problems[0]


@needs_restore_tools
def test_restore_drill_notices_an_old_backup(psql, tmp_path):

    import restore_drill

    source = f"postgresql://postgres@127.0.0.1:{psql.port}/postgres"

    report = restore_drill.drill(
        source_address=source,
        folder=tmp_path / "backup",
        age_target=-1
    )

    assert not report.passed

    assert any("old" in problem for problem in report.problems)


def test_restore_drill_keeps_the_password_off_the_command_line():

    import restore_drill

    settings = restore_drill.connection_settings(
        "postgresql://postgres.ref:p%40ss@db.example.com:6543/postgres"
    )

    assert settings == {
        "PGHOST": "db.example.com",
        "PGPORT": "6543",
        "PGUSER": "postgres.ref",
        "PGDATABASE": "postgres",
        "PGPASSWORD": "p@ss",
    }

    with pytest.raises(restore_drill.DrillFailed):
        restore_drill.connection_settings("https://db.example.com")

