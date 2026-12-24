import os

import pytest
from fastapi.testclient import TestClient

from tori.main import app

too_big = 2**63  # past bigint; Postgres refused it with a 500 before the bound


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", f"/api/admin/users?offset={too_big}"),
        ("GET", f"/api/admin/orders?offset={too_big}"),
        ("GET", f"/api/admin/stock/1?offset={too_big}"),
        ("GET", f"/api/admin/stock/{too_big}"),
        ("POST", f"/api/admin/stock/{too_big}"),
        ("GET", f"/api/admin/stock-balances/1?offset={too_big}"),
        ("GET", f"/api/admin/stock-balances/{too_big}"),
        ("GET", f"/api/admin/pickup-queue/{too_big}"),
        ("GET", f"/api/admin/pickup-calendar/{too_big}/2000-01-01"),
        ("GET", f"/api/admin/workshop-calendar/{too_big}/2000-01-01"),
    ],
)
def test_out_of_range_ids_are_refused_before_the_database(
    method: str, path: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The session never connects: the bound refuses first. Kept if a real database is set.
    monkeypatch.setenv(
        "DATABASE_URL",
        os.environ.get(
            "DATABASE_URL", "postgresql+psycopg://unused@127.0.0.1:1/unused"
        ),
    )
    response = TestClient(app).request(
        method, path, headers={"Origin": "http://localhost:5173"}
    )
    assert response.status_code == 422
