"""Pages that every visitor opens read in a fixed number of queries, not one per row."""

import demo_helpers
from fastapi.testclient import TestClient
from sqlalchemy import event
from test_checkout import origin

from tori.db import database_engine
from tori.main import app

empty_database = demo_helpers.empty_database


def test_lists_do_not_query_per_row(empty_database: None) -> None:
    code, output = demo_helpers.run("alembic", "upgrade", "head")
    assert code == 0, output
    code, output = demo_helpers.run("tori.demo")
    assert code == 0, output
    statements: list[str] = []

    def count(*args: object) -> None:
        statements.append(str(args[2]))

    engine = database_engine()
    event.listen(engine, "before_cursor_execute", count)
    try:
        with TestClient(app, base_url=origin) as client:
            for path, most in (
                ("/api/pickup-slots?store_id=1", 1),
                ("/api/test-rides/bikes", 2),
                ("/api/journal", 3),
                ("/api/bench/trek-fx-2-gen-4", 4),
            ):
                statements.clear()
                rows = client.get(path).json()
                assert len(rows) > most, path
                assert len(statements) <= most, (path, statements)
    finally:
        event.remove(engine, "before_cursor_execute", count)
