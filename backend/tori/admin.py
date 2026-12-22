from datetime import datetime
from typing import Annotated, Literal, cast
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field, JsonValue, StringConstraints
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from tori.admin_audit import AuditAction, audit_change
from tori.auth import current_user, require_origin
from tori.catalogue import Kind
from tori.db import Database
from tori.models import (
    AdminAuditEvent,
    Inventory,
    ProductTranslation,
    Store,
    User,
    Variant,
)
from tori.models import Product as CatalogueProduct

router = APIRouter(prefix="/admin")
Locale = Literal["vi", "en"]
Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=180)
]


def operator(user: Annotated[User, Depends(current_user)]) -> User:
    if user.role not in {"admin", "staff"}:
        raise HTTPException(403, "Staff access required")
    return user


Operator = Annotated[User, Depends(operator)]


class AuditEntry(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    occurred_at: datetime
    actor_id: UUID
    action: AuditAction
    subject_id: str | None
    store_id: int | None


class AuditPage(BaseModel):
    entries: list[AuditEntry]
    next_before: int | None


@router.get("/audit")
def audit_log(
    db: Database,
    user: Operator,
    response: Response,
    actor_id: UUID | None = None,
    action: AuditAction | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    before: Annotated[int | None, Query(gt=0, le=9_223_372_036_854_775_807)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
) -> AuditPage:
    if user.role != "admin":
        raise HTTPException(403, "Administrator access required")
    response.headers["Cache-Control"] = "no-store"
    if (
        (since is not None and since.utcoffset() is None)
        or (until is not None and until.utcoffset() is None)
        or (since is not None and until is not None and since >= until)
    ):
        raise HTTPException(422, "Use an increasing date range with time zones")
    query = select(AdminAuditEvent).order_by(AdminAuditEvent.id.desc()).limit(limit + 1)
    if actor_id is not None:
        query = query.where(AdminAuditEvent.actor_id == actor_id)
    if action is not None:
        query = query.where(AdminAuditEvent.action == action)
    if since is not None:
        query = query.where(AdminAuditEvent.occurred_at >= since)
    if until is not None:
        query = query.where(AdminAuditEvent.occurred_at < until)
    if before is not None:
        query = query.where(AdminAuditEvent.id < before)
    rows = list(db.scalars(query))
    return AuditPage(
        entries=[AuditEntry.model_validate(row) for row in rows[:limit]],
        next_before=rows[limit - 1].id if len(rows) > limit else None,
    )


class ProductCard(BaseModel):
    slug: str
    kind: Kind
    category: str
    name: str
    published: bool


class Copy(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)

    name: Name
    description: str = Field(max_length=5_000)


class ProductUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    revision: int = Field(ge=1)
    vi: Copy
    en: Copy
    category: (
        Annotated[
            str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)
        ]
        | None
    ) = None
    lifecycle: Literal["draft", "active", "archived"] | None = None


class Stock(BaseModel):
    sku: str
    store: str
    available: int


class Product(BaseModel):
    slug: str
    kind: Kind
    lifecycle: str
    provenance: dict[str, JsonValue]
    category: str
    published: bool
    revision: int
    translations: dict[str, Copy]
    stock: list[Stock]


@router.get("/products")
def products(
    db: Database, user: Operator, locale: Locale = "vi", kind: Kind | None = None
) -> list[ProductCard]:
    translations = (
        select(ProductTranslation.name)
        .where(
            ProductTranslation.product_id == CatalogueProduct.id,
            ProductTranslation.locale == locale,
        )
        .scalar_subquery()
    )
    query = select(CatalogueProduct, translations).order_by(CatalogueProduct.slug)
    if kind is not None:
        query = query.where(CatalogueProduct.kind == kind)
    rows = db.execute(query)
    return [
        ProductCard(
            slug=bike.slug,
            kind=cast(Kind, bike.kind),
            name=name or bike.slug,
            category=bike.category,
            published=bike.lifecycle == "active",
        )
        for bike, name in rows
    ]


def product_view(
    db: Session, bike: CatalogueProduct, user: User, locale: Locale
) -> Product:
    copy = db.scalars(
        select(ProductTranslation).where(ProductTranslation.product_id == bike.id)
    )
    stock = (
        select(
            Variant.sku,
            Store.name_vi if locale == "vi" else Store.name_en,
            func.sum(Inventory.on_hand - Inventory.held),
        )
        .select_from(Inventory)
        .join(Variant, Inventory.variant_id == Variant.id)
        .join(Store, Inventory.store_id == Store.id)
        .where(Variant.product_id == bike.id, Variant.archived.is_(False))
        .group_by(Variant.sku, Store.id)
        .order_by(Variant.sku, Store.code)
    )
    if user.role == "staff":
        stock = stock.where(Inventory.store_id == user.store_id)
    return Product(
        slug=bike.slug,
        kind=cast(Kind, bike.kind),
        lifecycle=bike.lifecycle,
        provenance=bike.provenance,
        category=bike.category,
        published=bike.lifecycle == "active",
        revision=bike.revision,
        translations={row.locale: Copy.model_validate(row) for row in copy},
        stock=[
            Stock(sku=sku, store=store, available=available)
            for sku, store, available in db.execute(stock)
        ],
    )


@router.get("/products/{slug}")
def product(slug: str, db: Database, user: Operator, locale: Locale = "vi") -> Product:
    bike = db.scalar(select(CatalogueProduct).where(CatalogueProduct.slug == slug))
    if bike is None:
        raise HTTPException(404, "Product not found")
    return product_view(db, bike, user, locale)


@router.patch("/products/{slug}", dependencies=[Depends(require_origin)])
def edit_product(
    slug: str,
    data: ProductUpdate,
    db: Database,
    user: Operator,
    locale: Locale = "vi",
) -> Product:
    if user.role != "admin":
        raise HTTPException(403, "Administrator access required")
    bike = db.scalar(
        select(CatalogueProduct).where(CatalogueProduct.slug == slug).with_for_update()
    )
    if bike is None:
        raise HTTPException(404, "Product not found")
    if bike.revision != data.revision:
        raise HTTPException(409, "Product was changed")
    for language, text in (("vi", data.vi), ("en", data.en)):
        row = db.get(ProductTranslation, (bike.id, language))
        if row is None:
            db.add(
                ProductTranslation(
                    product_id=bike.id, locale=language, **text.model_dump()
                )
            )
        else:
            row.name = text.name
            row.description = text.description
    if data.category is not None:
        bike.category = data.category
    if data.lifecycle is not None:
        bike.lifecycle = data.lifecycle
    bike.revision += 1
    audit_change(db, user.id, "product.edit", subject_id=bike.id)
    db.flush()
    result = product_view(db, bike, user, locale)
    db.commit()
    return result
