import os
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from pydantic import JsonValue
from sqlalchemy import select
from sqlalchemy.orm import Session

from tori.db import database_engine
from tori.demo import seed_demo
from tori.main import app
from tori.models import HardwareFitEvidence, Inventory, Store, Variant


@pytest.mark.skipif(
    "TORI_TEST_DATABASE_URL" not in os.environ,
    reason="Requires migrated disposable PostgreSQL",
)
def test_fit_requires_current_interface_and_installation_evidence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", os.environ["TORI_TEST_DATABASE_URL"])
    client = TestClient(app)
    request = {
        "host_sku": "TORI-GIANT-ESCAPE-DISC-2-3",
        "attachment_sku": "TORI-BONTRAGER-HANDLEBAR-WATER-BOTTLE-CAGE-CLAMP-1",
        "interface": "handlebar_clamp",
    }

    def result() -> tuple[str, str]:
        response = client.post("/api/fit/check", json=request)
        assert response.status_code == 200
        return response.json()["result"], response.json()["reason"]

    with Session(database_engine()) as db:
        seed_demo(db)
        db.commit()
        host = db.scalar(select(Variant).where(Variant.sku == request["host_sku"]))
        attachment = db.scalar(
            select(Variant).where(Variant.sku == request["attachment_sku"])
        )
        assert host is not None and attachment is not None
        assert result() == ("unknown", "exact_stock_lots_required")
        request.update(host_lot="measured-host", attachment_lot="measured-attachment")
        assert result() == ("unknown", "exact_stock_lots_required")
        store = db.scalar(select(Store.id).order_by(Store.id).limit(1))
        assert store is not None
        lots = [
            Inventory(store_id=store, variant_id=variant, lot=lot, on_hand=1)
            for variant, lot in (
                (host.id, request["host_lot"]),
                (attachment.id, request["attachment_lot"]),
                (attachment.id, "replacement"),
            )
        ]
        db.add_all(lots)
        db.commit()
        assert result() == ("unknown", "no_evidence_for_current_revisions")
        source: dict[str, JsonValue] = {
            "kind": "measurement",
            "reference": "Test fixture",
            "recorded_on": "2026-12-15",
        }
        row = HardwareFitEvidence(
            host_variant_id=host.id,
            attachment_variant_id=attachment.id,
            host_revision=host.revision,
            attachment_revision=attachment.revision,
            interface=request["interface"],
            evidence={
                "dimensions": {
                    "kind": "clamp",
                    "diameter": {"value": "1", "unit": "in"},
                    "minimum": {"value": "25.4", "unit": "mm"},
                    "maximum": {"value": "3.18", "unit": "cm"},
                },
                "host_source": source,
                "attachment_source": source,
            },
        )
        db.add(row)
        db.commit()
        try:
            assert result() == ("unknown", "no_evidence_for_current_revisions")
            row.host_lot = request["host_lot"]
            row.attachment_lot = request["attachment_lot"]
            db.commit()
            assert result() == ("unknown", "installation_clearance_unverified")
            row.evidence = {**row.evidence, "installation_source": source}
            db.commit()
            assert result() == ("fits", "interface_and_installation_verified")
            request["attachment_lot"] = "replacement"
            assert result() == ("unknown", "no_evidence_for_current_revisions")
            request["attachment_lot"] = "unverified"
            assert result() == ("unknown", "exact_stock_lots_required")
            request["attachment_lot"] = "measured-attachment"
            row.evidence = {**row.evidence, "curated_conflict": "Blocks brake cable"}
            db.commit()
            assert result() == ("does_not_fit", "Blocks brake cable")
            row.withdrawn_at = datetime.now(UTC)
            db.commit()
            assert result() == ("unknown", "evidence_withdrawn")
            row.host_revision = host.revision + 1
            db.commit()
            assert result() == ("unknown", "no_evidence_for_current_revisions")
        finally:
            db.delete(row)
            for stock in lots:
                db.delete(stock)
            db.commit()
