"""Import the dated real catalogue snapshot into the shop."""

import argparse
from itertools import product as combinations
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, Field, JsonValue, StringConstraints, TypeAdapter
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from tori.db import database_engine
from tori.models import (
    Bike,
    Inventory,
    Product,
    ProductFinish,
    ProductTranslation,
    Store,
    Variant,
)

KINDS = {
    "bikes": "bike",
    "accessories": "accessory",
    "helmets": "helmet",
    "parts": "part",
    "tools": "tool",
    "wear": "wear",
    "electronics": "electronics",
}


class Price(BaseModel):
    vnd: Annotated[int, Field(strict=True, gt=0, le=2**63 - 1)]


class Item(BaseModel):
    id: Annotated[str, StringConstraints(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")]
    department: str
    brand: str
    name: str
    category: str
    description: dict[str, str]
    colors: list[str] | None
    sizes: list[str] | dict[str, JsonValue] | None
    specs: dict[str, JsonValue] | None
    price: Price | None
    official_logo: dict[str, JsonValue] | None
    missing: list[str]


def seed_real_catalogue(db: Session, snapshot: Path) -> int:
    records = TypeAdapter(list[dict[str, JsonValue]]).validate_json(
        snapshot.read_bytes()
    )
    stores = db.scalars(select(Store.id).where(Store.code.in_(["hcmc", "hanoi"]))).all()
    if len(stores) != 2:
        raise RuntimeError("Apply the store migration before importing the catalogue")
    added = 0
    for record in records:
        item = Item.model_validate(record)
        kind = KINDS[item.department]
        # Serialize the importer on the product identity, including items without Bike rows.
        existing = db.scalar(select(Product.id).where(Product.slug == item.id))
        if existing is not None:
            continue
        bike_id = None
        specs = item.specs or {}
        if kind == "bike":
            bike_id = db.scalar(
                insert(Bike)
                .values(
                    slug=item.id, category=item.category, published=True, specs=specs
                )
                .on_conflict_do_nothing(index_elements=[Bike.slug])
                .returning(Bike.id)
            )
            if bike_id is None:
                continue
        product_id = db.scalar(
            insert(Product)
            .values(
                slug=item.id,
                bike_id=bike_id,
                kind=kind,
                category=item.category,
                specs=specs,
                lifecycle="active",
                provenance=record,
            )
            .on_conflict_do_nothing(index_elements=[Product.slug])
            .returning(Product.id)
        )
        if product_id is None:
            if bike_id is not None:
                raise RuntimeError(f"Conflicting product identity: {item.id}")
            continue
        for locale in ("vi", "en"):
            db.add(
                ProductTranslation(
                    product_id=product_id,
                    locale=locale,
                    name=f"{item.brand} {item.name}"
                    if not item.name.startswith(f"{item.brand} ")
                    else item.name,
                    description=item.description[locale],
                )
            )
        sizes = list(dict.fromkeys(item.sizes)) if isinstance(item.sizes, list) else []
        colors = list(dict.fromkeys(item.colors or []))
        db.add_all(
            ProductFinish(product_id=product_id, name=finish)
            for finish in colors or ([""] if bike_id is not None else [])
        )
        db.flush()
        # The shop's configurations and stock are sample data. Source option lists
        # and any supplier SKUs are kept separately in the original record.
        for number, (size, finish) in enumerate(
            combinations(sizes or [""], colors or [""]), 1
        ):
            options = {
                key: value
                for key, value in (("size", size), ("finish", finish))
                if value or bike_id is not None
            }
            variant = Variant(
                product_id=product_id,
                bike_id=bike_id,
                sku=f"TORI-{item.id.upper()}-{number}",
                size=size if bike_id is not None else None,
                finish=finish if bike_id is not None else None,
                options=options,
                price_vnd=item.price.vnd if item.price is not None else None,
            )
            db.add(variant)
            db.flush()
            db.add_all(
                Inventory(store_id=store, variant_id=variant.id, on_hand=2)
                for store in stores
            )
        added += 1
    return added


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    with Session(database_engine()) as session, session.begin():
        count = seed_real_catalogue(session, parser.parse_args().snapshot)
    print(f"Added {count} real products.")
