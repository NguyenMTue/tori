from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Select, exists, func, or_, select
from sqlalchemy.dialects.postgresql import insert

from tori.admin_audit import audit_change
from tori.auth import require_origin
from tori.checkout import lock_login_user
from tori.db import Database
from tori.fulfilment import staff_user
from tori.models import (
    Appointment,
    Order,
    OrderClaim,
    OrderHistory,
    OrderLine,
    OrderUnit,
    PickupSlot,
    Product,
    Review,
    ReviewChange,
    Shipment,
    Variant,
)
from tori.order_access import customer

router = APIRouter()


class ReviewText(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    rating: int = Field(strict=True, ge=1, le=5)
    body: str = Field(min_length=1, max_length=2000, pattern=r"^[^\x00]*$")


class Submission(ReviewText):
    line_id: UUID


class Purchase(BaseModel):
    line_id: UUID
    sku: str


def received_lines(slug: str, author: UUID) -> Select[OrderLine]:
    # Split shipments can deliver one unit before the rest of the same line.
    delivered = (
        exists()
        .where(
            Shipment.id == OrderUnit.shipment_id,
            Shipment.order_id == OrderLine.order_id,
            Shipment.store_id == OrderUnit.source_store_id,
            Shipment.status == "delivered",
            Shipment.delivered_at.is_not(None),
        )
        .correlate(OrderUnit, OrderLine)
    )
    collected = (
        exists()
        .where(
            Appointment.order_id == OrderLine.order_id,
            Appointment.state == "collected",
            PickupSlot.id == Appointment.slot_id,
            PickupSlot.store_id == OrderUnit.pickup_store_id,
            OrderHistory.order_id == Appointment.order_id,
            OrderHistory.operation == "collect",
        )
        .correlate(OrderUnit, OrderLine)
    )
    return (
        select(OrderLine)
        .join(Order)
        .outerjoin(OrderClaim, OrderClaim.order_id == Order.id)
        .join(Variant, Variant.id == OrderLine.variant_id)
        .join(Product, Product.id == Variant.product_id)
        .where(
            Product.slug == slug,
            Product.lifecycle == "active",
            Order.state == "kept",
            func.coalesce(OrderClaim.user_id, Order.principal) == author,
            exists().where(
                OrderUnit.line_id == OrderLine.id, or_(delivered, collected)
            ),
        )
    )


@router.get("/me/products/{slug}/review-lines")
def purchases(slug: str, request: Request, db: Database) -> list[Purchase] | None:
    user = lock_login_user(request, db)
    if user is None:
        return None
    if user.role != "customer":
        return []
    author = user.id
    lines = (
        received_lines(slug, author)
        .where(
            ~exists().where(Review.line_id == OrderLine.id, Review.author_id == author)
        )
        .order_by(Order.deadline.desc(), OrderLine.id)
    )
    return [Purchase(line_id=line.id, sku=line.sku) for line in db.scalars(lines)]


@router.get("/products/{slug}/reviews")
def reviews(slug: str, db: Database) -> list[ReviewText]:
    product = db.scalar(
        select(Product.id).where(Product.slug == slug, Product.lifecycle == "active")
    )
    if product is None:
        raise HTTPException(404, "Product not found")
    rows = db.execute(
        select(Review.rating, Review.body)
        .join(OrderLine)
        .join(Variant)
        .where(Variant.product_id == product, Review.hidden.is_(False))
        .order_by(Review.created_at.desc(), Review.line_id)
    )
    return [ReviewText(rating=rating, body=body) for rating, body in rows]


@router.post(
    "/products/{slug}/reviews", dependencies=[Depends(require_origin)], status_code=201
)
def publish(slug: str, data: Submission, request: Request, db: Database) -> ReviewText:
    with db.begin():
        author = customer(request, db).id
        line = db.scalar(
            received_lines(slug, author)
            .where(OrderLine.id == data.line_id)
            .with_for_update(of=Order)
        )
        if line is None:
            raise HTTPException(404, detail={"code": "purchase_not_found"})
        saved = db.scalar(
            insert(Review)
            .values(author_id=author, **data.model_dump())
            .on_conflict_do_nothing(index_elements=[Review.line_id, Review.author_id])
            .returning(Review.line_id)
        )
        if saved is None:
            raise HTTPException(409, detail={"code": "already_reviewed"})
    return ReviewText(rating=data.rating, body=data.body)


class ManagedReview(ReviewText):
    id: UUID
    hidden: bool


class Visibility(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    hidden: bool = Field(strict=True)
    reason: str = Field(min_length=1, max_length=500, pattern=r"^[^\x00]*$")


@router.get("/admin/products/{slug}/reviews")
def manage(slug: str, request: Request, db: Database) -> list[ManagedReview]:
    staff_user(request, db, admin_only=True)
    rows = db.scalars(
        select(Review)
        .join(OrderLine)
        .join(Variant)
        .join(Product)
        .where(Product.slug == slug)
        .order_by(Review.created_at.desc())
    )
    return [ManagedReview.model_validate(row, from_attributes=True) for row in rows]


@router.patch(
    "/admin/reviews/{review_id}",
    dependencies=[Depends(require_origin)],
    status_code=204,
)
def moderate(
    review_id: UUID, data: Visibility, request: Request, db: Database
) -> Response:
    with db.begin():
        actor = staff_user(request, db, admin_only=True)
        review = db.get(Review, review_id, with_for_update=True)
        if review is None:
            raise HTTPException(404, "Review not found")
        if review.hidden != data.hidden:
            review.hidden = data.hidden
            audit_change(db, actor.id, "review.moderate", subject_id=review_id)
            db.add(
                ReviewChange(
                    review_id=review_id,
                    actor_id=actor.id,
                    hidden=data.hidden,
                    reason=data.reason,
                )
            )
    return Response(status_code=204)
