"""
CoreStore Support: backup restore drill
(AT-28, v0.7 step 8).

A backup is only worth having if it can be put
back. This takes a backup of the database, restores
it into a throwaway Postgres on this machine,
checks what came back and reports how long it took.
The real database is only read. Nothing is restored
over it.

From the live database (takes the backup too):

    export SOURCE_DATABASE_URL='postgresql://...'
    python restore_drill.py --keep backups/2026-12-03

The address is under Project Settings -> Database
in Supabase (use the "session pooler" or direct
connection). It is read from the environment so it
does not end up in the shell history.

From a backup made earlier with --keep:

    python restore_drill.py --from backups/2026-12-03

What is checked after the restore:

  * the restore finished without an error;
  * every table has the same number of rows as the
    source (when the source was read in this run);
  * every table still has row-level security on;
  * a visitor (the anon role) can read no table;
  * no constraint was left unchecked;
  * the time taken is within the recovery target,
    and the backup is newer than the target age.

Needs the Postgres command-line tools (initdb,
pg_ctl, psql, pg_dump, pg_restore), at least as new
as the database's own version.

Only the tables CoreStore owns (the public schema)
and the list of accounts they refer to are backed
up here. Supabase's own backups cover the rest:
passwords, sessions and its configuration.
"""

import argparse
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time

from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import unquote, urlsplit


TOOLS = ("initdb", "pg_ctl", "psql", "pg_dump", "pg_restore")

# Targets from the specification (section 12).
RECOVERY_TARGET_SECONDS = 4 * 60 * 60

BACKUP_AGE_TARGET_SECONDS = 24 * 60 * 60

DUMP_NAME = "public.dump"

USERS_NAME = "users.csv"

COUNTS_NAME = "row_counts.txt"

# What a Supabase database has that the tables rely
# on: its roles, and the accounts the tables refer to.
PRELUDE = """
create role anon nologin;
create role authenticated nologin;
create role service_role nologin bypassrls;

create schema auth;

grant usage on schema auth to anon, authenticated, service_role;

create table auth.users (
    id uuid primary key,
    email text,
    email_confirmed_at timestamptz
);

create function auth.uid() returns uuid language sql stable as $$
    select nullif(current_setting('request.jwt.claim.sub', true), '')::uuid;
$$;
"""

TABLES = """
select c.relname
from pg_class c
join pg_namespace n on n.oid = c.relnamespace
where n.nspname = 'public' and c.relkind = 'r'
order by c.relname
"""


class DrillFailed(Exception):
    pass


@dataclass
class Report:

    steps: list[tuple[str, float]] = field(default_factory=list)

    findings: list[str] = field(default_factory=list)

    problems: list[str] = field(default_factory=list)

    tables: int = 0

    rows: int = 0

    @property
    def passed(self) -> bool:

        return not self.problems

    @property
    def restore_seconds(self) -> float:

        return sum(
            seconds for name, seconds in self.steps
            if name != "Backup taken"
        )

    def text(self) -> str:

        lines = ["", "RESTORE DRILL", "============="]

        for name, seconds in self.steps:
            lines.append(f"  {name:<34} {seconds:8.1f} s")

        lines.append(
            f"  {'Time to restore and check':<34} "
            f"{self.restore_seconds:8.1f} s"
        )

        lines.append("")

        for finding in self.findings:
            lines.append(f"  ok       {finding}")

        for problem in self.problems:
            lines.append(f"  FAILED   {problem}")

        lines.append("")

        lines.append(
            "RESULT: " + (
                "the backup can be restored."
                if self.passed
                else "the drill FAILED. See above."
            )
        )

        return "\n".join(lines)


def connection_settings(address: str) -> dict[str, str]:
    """
    The address as libpq settings, passed in the
    environment so the password is not on a command
    line.
    """

    parts = urlsplit(address)

    if parts.scheme not in ("postgres", "postgresql") or not parts.hostname:

        raise DrillFailed(
            "SOURCE_DATABASE_URL must look like "
            "postgresql://user:password@host:port/database"
        )

    settings = {
        "PGHOST": parts.hostname,
        "PGPORT": str(parts.port or 5432),
        "PGUSER": unquote(parts.username or "postgres"),
        "PGDATABASE": unquote(parts.path.lstrip("/") or "postgres"),
    }

    if parts.password:
        settings["PGPASSWORD"] = unquote(parts.password)

    return settings


def run(
    *command: str,
    settings: dict[str, str] | None = None,
    stdin: str | None = None,
    timeout: int = 3600
) -> subprocess.CompletedProcess:

    return subprocess.run(
        command,
        capture_output=True,
        text=True,
        input=stdin,
        timeout=timeout,
        env={**os.environ, "LC_ALL": "C", **(settings or {})}
    )


def must(result: subprocess.CompletedProcess, doing: str) -> str:

    if result.returncode != 0:

        raise DrillFailed(
            f"{doing} failed:\n{result.stderr.strip()[-2000:]}"
        )

    return result.stdout


def query(settings: dict[str, str], sql: str) -> list[str]:

    out = must(
        run(
            "psql", "-X", "-q", "-A", "-t",
            "-v", "ON_ERROR_STOP=1", "-c", sql,
            settings=settings
        ),
        "Reading the database"
    )

    return [line for line in out.splitlines() if line]


def row_counts(settings: dict[str, str]) -> dict[str, int]:

    counts = {}

    for table in query(settings, TABLES):

        counts[table] = int(query(
            settings,
            f'select count(*) from public."{table}"'
        )[0])

    return counts


def free_port() -> int:

    with socket.socket() as probe:

        probe.bind(("127.0.0.1", 0))

        return probe.getsockname()[1]


# =========================================
# TAKE THE BACKUP
# =========================================

def take_backup(source: dict[str, str], folder: Path) -> dict[str, int]:

    folder.mkdir(parents=True, exist_ok=True)

    must(
        run(
            "pg_dump", "--schema=public", "--format=custom",
            "--no-owner", f"--file={folder / DUMP_NAME}",
            settings=source
        ),
        "Taking the backup"
    )

    users = must(
        run(
            "psql", "-X", "-q", "-v", "ON_ERROR_STOP=1", "-c",
            "copy (select id, email, email_confirmed_at "
            "from auth.users) to stdout with (format csv)",
            settings=source
        ),
        "Copying the list of accounts"
    )

    (folder / USERS_NAME).write_text(users)

    counts = row_counts(source)

    (folder / COUNTS_NAME).write_text(
        "".join(f"{table}\t{count}\n" for table, count in counts.items())
    )

    # The backup holds customer details.
    for name in (DUMP_NAME, USERS_NAME, COUNTS_NAME):
        os.chmod(folder / name, 0o600)

    return counts


def saved_counts(folder: Path) -> dict[str, int] | None:

    file = folder / COUNTS_NAME

    if not file.exists():
        return None

    return {
        table: int(count)
        for table, count in (
            line.split("\t") for line in file.read_text().splitlines()
        )
    }


# =========================================
# RESTORE AND CHECK
# =========================================

def restore_and_check(
    folder: Path,
    expected: dict[str, int] | None,
    report: Report
) -> None:

    dump = folder / DUMP_NAME

    if not dump.exists():
        raise DrillFailed(f"No backup found at {dump}.")

    scratch = Path(tempfile.mkdtemp(prefix="corestore-restore-"))

    data = scratch / "data"

    port = free_port()

    local = {
        "PGHOST": "127.0.0.1",
        "PGPORT": str(port),
        "PGUSER": "postgres",
        "PGDATABASE": "postgres",
    }

    started = False

    try:

        began = time.monotonic()

        must(
            run(
                "initdb", "-D", str(data), "-U", "postgres",
                "-A", "trust", "-E", "UTF8", "--locale=C"
            ),
            "Creating the throwaway database"
        )

        must(
            run(
                "pg_ctl", "-D", str(data), "-w", "-t", "120",
                "-l", str(scratch / "server.log"),
                "-o", (
                    f"-p {port} -c listen_addresses=127.0.0.1 "
                    "-c unix_socket_directories=''"
                ),
                "start"
            ),
            "Starting the throwaway database"
        )

        started = True

        must(
            run(
                "psql", "-X", "-q", "-v", "ON_ERROR_STOP=1", "-f", "-",
                settings=local, stdin=PRELUDE
            ),
            "Preparing the throwaway database"
        )

        users = folder / USERS_NAME

        if users.exists():

            must(
                run(
                    "psql", "-X", "-q", "-v", "ON_ERROR_STOP=1", "-c",
                    "copy auth.users (id, email, email_confirmed_at) "
                    "from stdin with (format csv)",
                    settings=local, stdin=users.read_text()
                ),
                "Loading the list of accounts"
            )

        report.steps.append(
            ("Throwaway database ready", time.monotonic() - began)
        )

        began = time.monotonic()

        restored = run(
            "pg_restore", "--no-owner", "--dbname=postgres", str(dump),
            settings=local
        )

        # The empty database already has a "public"
        # schema. That one message is expected.
        errors = [
            line for line in restored.stderr.splitlines()
            if "error:" in line.lower()
            and 'schema "public" already exists' not in line
            and "errors ignored on restore" not in line
        ]

        report.steps.append(("Backup restored", time.monotonic() - began))

        if errors:

            report.problems.append(
                f"The restore reported {len(errors)} error(s). "
                f"First: {errors[0][:300]}"
            )

        else:

            report.findings.append("The restore finished without an error.")

        began = time.monotonic()

        check(local, expected, report)

        report.steps.append(("Checks", time.monotonic() - began))

    finally:

        if started:
            run("pg_ctl", "-D", str(data), "-m", "immediate", "stop")

        shutil.rmtree(scratch, ignore_errors=True)


def check(
    local: dict[str, str],
    expected: dict[str, int] | None,
    report: Report
) -> None:

    counts = row_counts(local)

    report.tables = len(counts)

    report.rows = sum(counts.values())

    if not counts:

        report.problems.append("No tables came back.")

        return

    if expected is None:

        report.findings.append(
            f"{report.tables} tables and {report.rows} rows came back "
            "(not compared: the source's counts were not saved)."
        )

    else:

        different = sorted(
            table for table in set(expected) | set(counts)
            if expected.get(table) != counts.get(table)
        )

        if different:

            report.problems.append(
                "Row counts differ from the source in: "
                + ", ".join(
                    f"{table} ({expected.get(table, 'missing')} -> "
                    f"{counts.get(table, 'missing')})"
                    for table in different[:10]
                )
            )

        else:

            report.findings.append(
                f"All {report.tables} tables have the same number of "
                f"rows as the source ({report.rows} in total)."
            )

    unprotected = query(local, """
        select c.relname from pg_class c
        join pg_namespace n on n.oid = c.relnamespace
        where n.nspname = 'public' and c.relkind = 'r'
          and not c.relrowsecurity
        order by 1
    """)

    if unprotected:

        report.problems.append(
            "Row-level security is off on: " + ", ".join(unprotected)
        )

    else:

        report.findings.append(
            "Row-level security is on for every table."
        )

    open_tables = query(local, """
        select c.relname from pg_class c
        join pg_namespace n on n.oid = c.relnamespace
        where n.nspname = 'public' and c.relkind = 'r'
          and has_table_privilege('anon', c.oid, 'select')
        order by 1
    """)

    if open_tables:

        report.problems.append(
            "A visitor (anon) can read: " + ", ".join(open_tables)
        )

    else:

        report.findings.append("A visitor (anon) can read no table.")

    unchecked = query(local, """
        select conname from pg_constraint c
        join pg_namespace n on n.oid = c.connamespace
        where n.nspname = 'public' and not c.convalidated
        order by 1
    """)

    if unchecked:

        report.problems.append(
            "Constraints left unchecked: " + ", ".join(unchecked[:10])
        )

    else:

        report.findings.append("Every constraint was checked.")


# =========================================
# THE DRILL
# =========================================

def drill(
    source_address: str | None = None,
    folder: Path | None = None,
    recovery_target: float = RECOVERY_TARGET_SECONDS,
    age_target: float = BACKUP_AGE_TARGET_SECONDS
) -> Report:
    """
    source_address: take a fresh backup from this
    database first. folder: where the backup is, or
    is to be kept. With a source and no folder, the
    backup is deleted afterwards.
    """

    missing = [tool for tool in TOOLS if not shutil.which(tool)]

    if missing:

        raise DrillFailed(
            "Postgres tools not found: " + ", ".join(missing)
        )

    report = Report()

    temporary = None

    if folder is None:

        if not source_address:
            raise DrillFailed("Give a source database or a backup folder.")

        temporary = Path(tempfile.mkdtemp(prefix="corestore-backup-"))

        folder = temporary

    try:

        if source_address:

            began = time.monotonic()

            expected = take_backup(
                connection_settings(source_address), folder
            )

            report.steps.append(("Backup taken", time.monotonic() - began))

        else:

            expected = saved_counts(folder)

        dump = folder / DUMP_NAME

        age = (
            time.time() - dump.stat().st_mtime if dump.exists() else None
        )

        restore_and_check(folder, expected, report)

        if age is not None:

            hours = age / 3600

            if age > age_target:

                report.problems.append(
                    f"The backup is {hours:.1f} hours old: older than "
                    f"the {age_target / 3600:.0f}-hour target."
                )

            else:

                report.findings.append(
                    f"The backup is {hours:.1f} hours old (target: "
                    f"under {age_target / 3600:.0f})."
                )

        if report.restore_seconds > recovery_target:

            report.problems.append(
                f"Restoring took {report.restore_seconds:.0f} s: longer "
                f"than the {recovery_target / 3600:.0f}-hour target."
            )

        else:

            report.findings.append(
                f"Restoring took {report.restore_seconds:.0f} s (target: "
                f"under {recovery_target / 3600:.0f} hours)."
            )

    finally:

        if temporary:
            shutil.rmtree(temporary, ignore_errors=True)

    return report


def main(arguments: list[str]) -> int:

    parser = argparse.ArgumentParser(
        description="Restore a CoreStore backup into a throwaway "
                    "database and check it."
    )

    parser.add_argument(
        "--from", dest="folder", type=Path,
        help="a backup folder made earlier with --keep"
    )

    parser.add_argument(
        "--keep", type=Path,
        help="take a fresh backup and keep it in this folder"
    )

    options = parser.parse_args(arguments)

    source = os.getenv("SOURCE_DATABASE_URL", "").strip()

    if options.folder and options.keep:

        print("Use --from or --keep, not both.")

        return 2

    if not options.folder and not source:

        print(
            "Set SOURCE_DATABASE_URL to take a fresh backup, or use "
            "--from with a backup folder."
        )

        return 2

    try:

        report = drill(
            source_address=None if options.folder else source,
            folder=options.folder or options.keep
        )

    except DrillFailed as failure:

        print(f"The drill could not run: {failure}")

        return 1

    print(report.text())

    return 0 if report.passed else 1


if __name__ == "__main__":

    sys.exit(main(sys.argv[1:]))
