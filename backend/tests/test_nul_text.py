import os
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from tori.db import database_engine
from tori.demo import seed_demo
from tori.main import app
from tori.models import Store


@pytest.mark.skipif(
    "TORI_TEST_DATABASE_URL" not in os.environ,
    reason="Requires migrated disposable PostgreSQL",
)
@pytest.mark.parametrize(
    "method,path,body",
    [
        (
            "get",
            "/api/workshop/availability?store_id={store}&day={day}&service=%00",
            None,
        ),
        (
            "post",
            "/api/fit/check",
            {"host_sku": "\x00", "attachment_sku": "x", "interface": "pedal_thread"},
        ),
        ("get", "/api/products/x%00", None),
        ("get", "/api/products/x%00/warranty", None),
        ("get", "/api/products/x%00/reviews", None),
        ("get", "/api/products/x/parts?sku=%00", None),
        ("get", "/api/bench/x%00", None),
    ],
    ids=["workshop", "fit", "product", "warranty", "reviews", "parts", "bench"],
)
def test_nul_in_text_input_is_a_validation_error(
    monkeypatch: pytest.MonkeyPatch, method: str, path: str, body: object
) -> None:
    monkeypatch.setenv("DATABASE_URL", os.environ["TORI_TEST_DATABASE_URL"])
    with Session(database_engine()) as db:
        seed_demo(db)
        db.commit()
        store = db.scalars(select(Store.id).order_by(Store.id)).first()
    client = TestClient(app)
    url = path.format(store=store, day=date.today())
    response = client.request(method, url, json=body)
    assert response.status_code == 422
    assert response.json()["detail"][0]["type"] == "nul_character"
