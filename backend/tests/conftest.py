"""Give every pytest-xdist worker its own copy of the migrated test database.

Tests commit, use threads with their own connections and run migrations, so they
cannot share one database or roll back per test. The controller clones the database
once per worker before that worker starts, so nothing is connected to the template
while it is copied; each worker then points its environment at its own clone.
Without xdist this file does nothing.
"""

import os
from typing import Any

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, make_url

clones: list[str] = []


def clone_url(worker: str) -> URL:
    url = make_url(os.environ["TORI_TEST_DATABASE_URL"])
    return url.set(database=f"{url.database}_{worker}")


def on_server(*statements: str) -> None:
    url = make_url(os.environ["TORI_TEST_DATABASE_URL"]).set(database="postgres")
    server = create_engine(url, isolation_level="AUTOCOMMIT")
    try:
        with server.connect() as db:
            for statement in statements:
                db.execute(text(statement))
    finally:
        server.dispose()


@pytest.hookimpl(optionalhook=True)
def pytest_configure_node(node: Any) -> None:  # xdist WorkerController, untyped
    """Runs on the controller just before a worker process starts."""
    if "TORI_TEST_DATABASE_URL" not in os.environ:
        return
    template = make_url(os.environ["TORI_TEST_DATABASE_URL"]).database
    clone = clone_url(node.gateway.id).database
    on_server(
        f'DROP DATABASE IF EXISTS "{clone}" WITH (FORCE)',
        f'CREATE DATABASE "{clone}" TEMPLATE "{template}"',
    )
    clones.append(f'DROP DATABASE IF EXISTS "{clone}" WITH (FORCE)')


def pytest_configure(config: pytest.Config) -> None:
    worker = os.environ.get("PYTEST_XDIST_WORKER")
    if worker is None or "TORI_TEST_DATABASE_URL" not in os.environ:
        return
    base = os.environ["TORI_TEST_DATABASE_URL"]
    clone = clone_url(worker).render_as_string(hide_password=False)
    os.environ["TORI_TEST_DATABASE_URL"] = clone
    if os.environ.get("DATABASE_URL") == base:
        os.environ["DATABASE_URL"] = clone


def pytest_unconfigure(config: pytest.Config) -> None:
    if clones:
        on_server(*clones)
