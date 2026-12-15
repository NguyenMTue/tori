from datetime import date
from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select

from tori.db import Database
from tori.models import (
    Bike,
    BikeMedia,
    BikeTranslation,
    ExchangeRate,
    Inventory,
    Variant,
)
from tori.rates import charge_minor, database_time, latest_rate, local_time

router = APIRouter()
Language = Literal["vi", "en"]


class RateView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    source: str
    effective_on: date


class BikeCard(BaseModel):
    slug: str
    category: str
    name: str
    demo: bool
    revision: int
    from_price_vnd: int
    from_price_usd_minor: int | None
    usd_rate: RateView | None
    available: int


class VariantView(BaseModel):
    sku: str
    size: str
    finish: str
    price_vnd: int
    price_usd_minor: int | None
    available: int
    revision: int


class MediaView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    glb_path: str
    poster_path: str
    angle_paths: list[str]
    usdz_path: str | None
    reference_size: str


class BikeDetail(BaseModel):
    slug: str
    category: str
    name: str
    description: str
    demo: bool
    revision: int
    specs: dict[str, Any]
    usd_rate: RateView | None
    variants: list[VariantView]
    media: MediaView | None


availability = (
    select(
        Inventory.variant_id,
        func.sum(Inventory.on_hand - Inventory.held).label("quantity"),
    )
    .group_by(Inventory.variant_id)
    .subquery()
)
quantity = func.coalesce(availability.c.quantity, 0)
visible_variants = Variant.archived.is_(False)


def catalogue_rate(db: Database, locale: Language) -> ExchangeRate | None:
    if locale == "en":
        return latest_rate(db, database_time(db).astimezone(local_time).date())
    return None


@router.get("/bikes")
def list_bikes(
    db: Database,
    locale: Language = "vi",
    category: Annotated[str | None, Query(max_length=80)] = None,
    size: Annotated[str | None, Query(max_length=30)] = None,
    min_price_vnd: Annotated[int | None, Query(ge=0, le=2**63 - 1)] = None,
    max_price_vnd: Annotated[int | None, Query(ge=0, le=2**63 - 1)] = None,
    in_stock: bool = False,
    limit: Annotated[int, Query(ge=1, le=100)] = 24,
    offset: Annotated[int, Query(ge=0, le=2**31 - 1)] = 0,
) -> list[BikeCard]:
    if (
        min_price_vnd is not None
        and max_price_vnd is not None
        and min_price_vnd > max_price_vnd
    ):
        raise HTTPException(422, "Minimum price exceeds maximum price")
    query = (
        select(
            Bike, BikeTranslation.name, func.min(Variant.price_vnd), func.sum(quantity)
        )
        .join(BikeTranslation, BikeTranslation.bike_id == Bike.id)
        .join(Variant, Variant.bike_id == Bike.id)
        .outerjoin(availability, availability.c.variant_id == Variant.id)
        .where(Bike.published, BikeTranslation.locale == locale, visible_variants)
        .group_by(Bike.id, BikeTranslation.name)
        .order_by(Bike.slug)
        .limit(limit)
        .offset(offset)
    )
    if category is not None:
        query = query.where(Bike.category == category)
    if size is not None:
        query = query.where(Variant.size == size)
    if min_price_vnd is not None:
        query = query.where(Variant.price_vnd >= min_price_vnd)
    if max_price_vnd is not None:
        query = query.where(Variant.price_vnd <= max_price_vnd)
    if in_stock:
        query = query.where(quantity > 0)
    rate = catalogue_rate(db, locale)
    rate_view = RateView.model_validate(rate) if rate else None
    return [
        BikeCard(
            slug=bike.slug,
            category=bike.category,
            name=name,
            demo=bike.demo,
            revision=bike.revision,
            from_price_vnd=price,
            from_price_usd_minor=charge_minor(price, rate) if rate else None,
            usd_rate=rate_view,
            available=stock,
        )
        for bike, name, price, stock in db.execute(query)
    ]


@router.get("/bikes/{slug}")
def bike_detail(slug: str, db: Database, locale: Language = "vi") -> BikeDetail:
    result = db.execute(
        select(Bike, BikeTranslation)
        .join(BikeTranslation)
        .where(Bike.published, Bike.slug == slug, BikeTranslation.locale == locale)
    ).one_or_none()
    if result is None:
        raise HTTPException(404, "Bike not found")
    bike, translation = result
    rate = catalogue_rate(db, locale)
    variants = db.execute(
        select(Variant, quantity)
        .outerjoin(availability, availability.c.variant_id == Variant.id)
        .where(Variant.bike_id == bike.id, visible_variants)
        .order_by(Variant.sku)
    )
    media = db.scalar(
        select(BikeMedia).where(
            BikeMedia.bike_id == bike.id, BikeMedia.reviewed_at.is_not(None)
        )
    )
    return BikeDetail(
        slug=bike.slug,
        category=bike.category,
        name=translation.name,
        description=translation.description,
        demo=bike.demo,
        revision=bike.revision,
        specs=bike.specs,
        usd_rate=RateView.model_validate(rate) if rate else None,
        media=MediaView.model_validate(media) if media else None,
        variants=[
            VariantView(
                sku=variant.sku,
                size=variant.size,
                finish=variant.finish,
                price_vnd=variant.price_vnd,
                price_usd_minor=charge_minor(variant.price_vnd, rate) if rate else None,
                available=stock,
                revision=variant.revision,
            )
            for variant, stock in variants
        ],
    )
