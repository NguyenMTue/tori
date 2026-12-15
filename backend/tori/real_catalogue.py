"""Import the dated real catalogue snapshot into the shop."""

import argparse
from datetime import date
from decimal import Decimal
from itertools import product as combinations
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, Field, JsonValue, StringConstraints, TypeAdapter
from sqlalchemy import select, update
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


def sourced_weight_grams(item: Item, record: dict[str, JsonValue]) -> int | None:
    # An exact product-level mass applies to the single, unoptioned add-on.
    if item.department == "bikes" or isinstance(item.sizes, list) or item.colors:
        return None
    sources = record.get("sources")
    weight = record.get("weight")
    if "weight" in item.missing or not isinstance(sources, dict):
        return None
    source = sources.get("weight")
    if not isinstance(source, dict) or source != sources.get("identity"):
        return None
    url, accessed = source.get("url"), source.get("accessed_on")
    if not isinstance(url, str) or not url.startswith(("https://", "http://")):
        return None
    if not isinstance(accessed, str):
        return None
    try:
        date.fromisoformat(accessed)
    except ValueError:
        return None
    if not isinstance(weight, dict) or len(weight) != 1:
        return None
    unit, amount = next(iter(weight.items()))
    if unit not in {"g", "kg"} or type(amount) not in (int, float):
        return None
    grams = Decimal(str(amount)) * (1000 if unit == "kg" else 1)
    if not grams.is_finite() or not 0 < grams <= 2**63 - 1:
        return None
    return int(grams) if grams == grams.to_integral_value() else None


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
        grams = sourced_weight_grams(item, record)
        sku_prefix = f"TORI-{item.id.upper()}"
        # Serialize the importer on the product identity, including items without Bike rows.
        existing = db.scalar(select(Product).where(Product.slug == item.id))
        if existing is not None:
            if (
                grams is not None
                and existing.kind == kind
                and existing.provenance == record
            ):
                db.execute(
                    update(Variant)
                    .where(
                        Variant.product_id == existing.id,
                        Variant.sku == f"{sku_prefix}-1",
                        Variant.options == {},
                        Variant.weight_grams.is_(None),
                    )
                    .values(weight_grams=grams, revision=Variant.revision + 1)
                )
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
                sku=f"{sku_prefix}-{number}",
                size=size if bike_id is not None else None,
                finish=finish if bike_id is not None else None,
                options=options,
                price_vnd=item.price.vnd if item.price is not None else None,
                weight_grams=grams,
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
