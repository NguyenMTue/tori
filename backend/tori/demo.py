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

demo_bikes = (
    ("city", "Phố Mây", "Cloud Lane", 6_500_000),
    ("road", "Gió Sớm", "First Wind", 23_900_000),
    ("mountain", "Dốc Nắng", "Sun Ridge", 16_900_000),
    ("gravel", "Đường Đá", "Stone Path", 21_500_000),
    ("hybrid", "Sông Xanh", "Blue River", 9_900_000),
    ("folding", "Cánh Nhỏ", "Little Wing", 8_500_000),
)


def seed_demo(db: Session) -> int:
    stores = db.scalars(select(Store.id).where(Store.code.in_(["hcmc", "hanoi"]))).all()
    if len(stores) != 2:
        raise RuntimeError("Apply the store migration before seeding demo bikes")
    added = 0
    for category, name_vi, name_en, price in demo_bikes:
        bike_id = db.scalar(
            insert(Bike)
            .values(
                slug=f"demo-{category}", category=category, demo=True, published=True
            )
            .on_conflict_do_nothing(index_elements=[Bike.slug])
            .returning(Bike.id)
        )
        if bike_id is None:
            continue
        product = Product(
            bike_id=bike_id,
            slug=f"demo-{category}",
            kind="bike",
            category=category,
            lifecycle="active",
        )
        db.add(product)
        db.flush()
        db.add_all(
            [
                ProductTranslation(
                    product_id=product.id,
                    locale="vi",
                    name=name_vi,
                    description="Xe đạp minh họa.",
                ),
                ProductTranslation(
                    product_id=product.id,
                    locale="en",
                    name=name_en,
                    description="Demo bicycle.",
                ),
            ]
        )
        db.add(ProductFinish(product_id=product.id, name="standard"))
        db.flush()
        variant = Variant(
            bike_id=bike_id,
            product_id=product.id,
            options={"size": "M", "finish": "standard"},
            sku=f"DEMO-{category.upper()}-M",
            size="M",
            finish="standard",
            price_vnd=price,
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
    with Session(database_engine()) as session, session.begin():
        count = seed_demo(session)
    print(f"Added {count} demo bikes.")
