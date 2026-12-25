"""Run backup.sh and restore.sh on a filled database, with the real PostgreSQL tools.

Only `docker compose` is replaced: its service commands run on the test server.
"""

import os
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from uuid import uuid4

import demo_helpers
import pytest
from conftest import on_server
from demo_helpers import backend, run
from sqlalchemy import create_engine, make_url, text

pytestmark = pytest.mark.skipif(
    sys.platform != "linux" or shutil.which("docker") is None,
    reason="The PostgreSQL tools run in Docker on the network of the host",
)
empty_database = demo_helpers.empty_database
# Both name network addresses, or help to. No backup may keep them.
PRIVATE = {"assistant_address_keys", "login_limits"}

# Called as: docker compose --env-file ENV -f FILE COMMAND ...
FAKE_COMPOSE = r"""#!/usr/bin/env bash
set -euo pipefail
shift 5
case $1 in
exec)
    exec "$REAL_DOCKER" run --rm -i --network host -e PGPORT -e POSTGRES_DB \
        -e POSTGRES_USER -e POSTGRES_PASSWORD "$POSTGRES_IMAGE" "${@:4}" ;;
run)
    shift
    while [[ $1 == -* ]]; do if [[ $1 == --pull ]]; then shift; fi; shift; done
    if [[ $1 == photos ]]; then exec tar -C "$PHOTOS" "${@:2}"; fi
    cd "$BACKEND" && exec "${@:2}" ;;
ps) echo api ;;
stop | start) echo "$*" >> "$SERVICES" ;;
*) exit 64 ;;
esac
"""


@pytest.fixture
def script(
    empty_database: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Callable[..., str]:
    """Run a script of the server beside a migrated and filled database."""
    assert run("alembic", "upgrade", "head")[0] == 0
    on_database(
        "INSERT INTO login_limits VALUES ('198.51.100.7', now(), 1)",
        "INSERT INTO assistant_address_keys VALUES (current_date, 'secret')",
        "INSERT INTO assistant_daily_turns VALUES (current_date, gen_random_uuid(), 1)",
    )
    release = tmp_path / "state" / "releases" / "test"
    for folder in (release, tmp_path / "photos", tmp_path / "bin"):
        folder.mkdir(parents=True)
    (tmp_path / "state" / "active").write_text("test\n")
    (tmp_path / "photos" / "bike.webp").write_bytes(b"photo")
    compose = (backend.parent / "compose.prod.yaml").read_text()
    (release / "compose.prod.yaml").write_text(compose)
    url = make_url(os.environ["DATABASE_URL"])
    for name, value in {
        "REAL_DOCKER": shutil.which("docker"),
        "POSTGRES_IMAGE": compose.split("&postgres-image ")[1].split()[0],
        "POSTGRES_DB": url.database,
        "POSTGRES_USER": url.username,
        "POSTGRES_PASSWORD": url.password or "unused",
        "PGPORT": url.port or 5432,
        "PHOTOS": tmp_path / "photos",
        "SERVICES": tmp_path / "services",
        "BACKEND": backend,
        "TORI_DEPLOY_DIR": tmp_path / "state",
        "TORI_ENV_FILE": "/dev/null",
        "PATH": f"{tmp_path / 'bin'}:{Path(sys.executable).parent}:{os.environ['PATH']}",
    }.items():
        monkeypatch.setenv(name, str(value))
    docker = tmp_path / "bin" / "docker"
    docker.write_text(FAKE_COMPOSE)
    docker.chmod(0o755)

    def call(name: str, *arguments: str) -> str:
        done = subprocess.run(
            [backend.parent / name, *arguments],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        assert done.returncode == 0, done.stderr
        return done.stdout.strip()

    return call


def on_database(*statements: str, name: str | None = None) -> dict[str, int]:
    """Run the statements, then count the rows of every table that has any."""
    url = make_url(os.environ["DATABASE_URL"])
    engine = create_engine(url.set(database=name or url.database))
    try:
        with engine.begin() as db:
            for statement in statements:
                db.execute(text(statement))
            tables = db.scalars(
                text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
            ).all()
            counts = {
                table: db.scalar(text(f'SELECT count(*) FROM "{table}"')) or 0
                for table in tables
            }
    finally:
        engine.dispose()
    return {table: count for table, count in counts.items() if count}


def without(counts: dict[str, int], tables: set[str]) -> dict[str, int]:
    assert tables <= counts.keys()
    return {table: count for table, count in counts.items() if table not in tables}


def test_a_backup_restores_everything_but_the_rows_about_addresses(
    script: Callable[..., str],
) -> None:
    filled = on_database()
    backup = script("backup.sh")
    rehearsal = f"rehearsal_{uuid4().hex}"
    try:
        script("restore.sh", backup, rehearsal)
        assert on_database(name=rehearsal) == without(filled, PRIVATE)
        assert on_database() == filled
    finally:
        on_server(f"DROP DATABASE IF EXISTS {rehearsal}")


def test_the_replaced_database_keeps_no_rows_about_addresses(
    script: Callable[..., str], tmp_path: Path
) -> None:
    filled = on_database()
    backup = script("backup.sh")
    later = "INSERT INTO login_limits VALUES ('198.51.100.8', now(), 1)"
    on_database(later)
    message = script("restore.sh", backup, "--live")
    kept = message.split()[-1].rstrip(".")
    assert kept.startswith("before_restore_")
    try:
        assert on_database() == without(filled, PRIVATE)
        # Its key and the hashes would still name the addresses of that day.
        assert on_database(name=kept) == without(
            filled, PRIVATE | {"assistant_daily_turns"}
        )
        services = (tmp_path / "services").read_text().splitlines()
        assert services == ["stop api", "start api"]
    finally:
        on_server(f"DROP DATABASE IF EXISTS {kept}")
