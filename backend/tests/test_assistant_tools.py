from collections.abc import Iterator
from uuid import uuid4

import pytest
import test_checkout
from sqlalchemy import select
from sqlalchemy.orm import Session

from tori.assistant_tools import Details, Search, details, search
from tori.db import database_engine
from tori.models import Product, ProductTranslation, Variant

pytestmark = test_checkout.pytestmark
checkout_data = test_checkout.checkout_data


@pytest.fixture
def catalogue() -> Iterator[tuple[Session, str]]:
    with Session(database_engine()) as db, db.begin():
        marker = uuid4().hex
        for kind in ("accessory", "helmet", "part", "tool", "wear", "electronics"):
            slug = f"{kind}-{marker}"
            product = Product(slug=slug, kind=kind, category="kids", lifecycle="active")
            db.add(product)
            db.flush()
            db.add(
                ProductTranslation(
                    product_id=product.id,
                    locale="vi",
                    name=f"Mũ {marker}",
                    description="Bảo vệ",
                )
            )
            db.add(
                Variant(
                    product_id=product.id,
                    sku=slug,
                    options={"size": "M"},
                    price_vnd=100_000 if kind != "helmet" else None,
                )
            )
        db.flush()
        yield db, marker
        db.rollback()


@pytest.mark.usefixtures("checkout_data")
def test_department_and_variant_filters(catalogue: tuple[Session, str]) -> None:
    db, marker = catalogue
    cards = search(db, Search(category="kids", keywords=f"mu {marker}", size="m"), "vi")
    assert {card.kind for card in cards} == {
        "accessory",
        "helmet",
        "part",
        "tool",
        "wear",
        "electronics",
    }
    assert cards[-1].kind == "helmet" and cards[-1].from_price_vnd is None
    assert (
        search(db, Search(kind="helmet", keywords=marker, max_price_vnd=100_000), "vi")
        == []
    )
    assert search(db, Search(kind="part", keywords=marker, in_stock=True), "vi") == []
    (part,) = search(
        db, Search(kind="part", keywords=marker, max_price_vnd=100_000), "vi"
    )
    assert part.from_price_vnd == 100_000 and part.available == 0


@pytest.mark.usefixtures("checkout_data")
def test_details_ignore_archived_variants_and_carry_server_prices(
    catalogue: tuple[Session, str],
) -> None:
    db, marker = catalogue
    part = f"part-{marker}"
    variant = db.scalar(select(Variant).where(Variant.sku == part))
    assert variant is not None
    resolved = details(db, Details(product_ids=[part, f"wear-{marker}"]), "vi")
    assert [card.from_price_vnd for card in resolved.cards] == [100_000, 100_000]
    assert resolved.comparison
    variant.archived = True
    db.flush()
    assert details(db, Details(product_ids=[part]), "vi").cards == []
