"""What the staff desk offers to pick from, per store."""

from uuid import uuid4

import pytest
import test_checkout
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from test_abuse_limits import visitor
from test_checkout import staff_login

from tori.db import database_engine
from tori.models import HardwareFitEvidence
from tori.rates import database_time

pytestmark = test_checkout.pytestmark
checkout_data = test_checkout.checkout_data


@pytest.mark.parametrize("checkout_data", ["accessory"], indirect=True)
def test_parts_to_pick_are_those_on_the_shelf_of_the_own_store(
    checkout_data: tuple[TestClient, str, list[int]],
) -> None:
    _, sku, (store, other) = checkout_data
    pin, _ = test_checkout.measured_fit(sku, store)
    path = f"/api/admin/repair-parts/{store}"
    with visitor(uuid4().hex) as clerk, visitor(uuid4().hex) as stranger:
        staff_login(clerk, store)
        staff_login(stranger, other)
        assert stranger.get(path).status_code == 404

        def lots(term: str) -> dict[str, int | None]:
            rows = clerk.get(path, params={"q": term}).json()
            assert {row["sku"] for row in rows} <= {sku}
            return {row["lot"]: row["fit_evidence_id"] for row in rows}

        assert lots(sku.lower())["tested-attachment"] == int(pin)
        assert lots(sku)["replacement"] is None
        assert lots("no such part") == {}
        # What the server would refuse for the quote is not offered as evidence.
        with Session(database_engine()) as db, db.begin():
            evidence = db.get_one(HardwareFitEvidence, int(pin))
            evidence.withdrawn_at = database_time(db)
        assert lots(sku)["tested-attachment"] is None
        assert visitor(uuid4().hex).get(path).status_code in (401, 403)
