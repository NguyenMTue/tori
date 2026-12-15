import secrets
from datetime import datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Path, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import ColumnElement, func, or_, select

from tori.auth import require_origin, session_cookie, session_lifetime, token_hash
from tori.db import Database
from tori.models import (
    Bike,
    Cart,
    CartLine,
    Checkout,
    GuestSession,
    Inventory,
    Quote,
    Store,
    User,
    Variant,
)
from tori.models import Session as LoginSession
from tori.rates import charge_minor, database_time, latest_rate, local_time

router = APIRouter()
guest_cookie = "__Host-tori-guest"


class StoreStock(BaseModel):
    store_id: int
    available: int
    revision: int


class CartItem(BaseModel):
    sku: str
    size: str
    finish: str
    quantity: int
    unit_vnd: int
    variant_revision: int
    stock: list[StoreStock]


class CartView(BaseModel):
    checkout_id: UUID
    revision: int
    server_time: datetime
    lines: list[CartItem]


class CartRevision(BaseModel):
    revision: int = Field(gt=0)


class CartEdit(CartRevision):
    quantity: int = Field(gt=0, le=2_147_483_647)


class QuoteRequest(CartRevision):
    checkout_id: UUID
    locale: Literal["vi", "en"]
    pickup_store_id: int = Field(gt=0, le=2_147_483_647)


class Allocation(BaseModel):
    sku: str
    store_id: int
    quantity: int
    unit_minor: int


class QuoteView(BaseModel):
    quote_id: UUID
    checkout_id: UUID
    cart_revision: int
    server_time: datetime
    expires_at: datetime
    currency: Literal["VND", "USD"]
    rate_id: int | None
    rate_stale: bool
    pickup_store_id: int
    transfer_days: tuple[int, int] | None
    allocations: list[Allocation]
    total_minor: int


Sku = Annotated[str, Path(min_length=1, max_length=128)]


def conflict(code: str, **recovery: int | str) -> HTTPException:
    return HTTPException(409, detail={"code": code, **recovery})


def active_checkout(request: Request, response: Response, db: Database) -> Checkout:
    response.headers["Cache-Control"] = "no-store"
    token = request.cookies.get(session_cookie)
    user = None
    if token:
        user = db.scalar(
            select(User)
            .join(LoginSession, User.id == LoginSession.user_id)
            .where(
                LoginSession.token_hash == token_hash(token),
                LoginSession.expires_at > func.clock_timestamp(),
                LoginSession.role == User.role,
                User.active,
            )
            .with_for_update(of=User)
        )
        if user is None or user.role != "customer":
            raise HTTPException(401, detail={"code": "customer_session_required"})

    guest_token = request.cookies.get(guest_cookie)
    guest = None
    if guest_token:
        guest = db.scalar(
            select(GuestSession)
            .where(
                GuestSession.token_hash == token_hash(guest_token),
                GuestSession.expires_at > func.clock_timestamp(),
            )
            .with_for_update()
        )

    if user is None and guest is None:
        guest_token = secrets.token_urlsafe(32)
        guest = GuestSession(
            token_hash=token_hash(guest_token),
            expires_at=database_time(db) + session_lifetime,
        )
        db.add(guest)
        db.flush()
        response.set_cookie(
            guest_cookie,
            guest_token,
            max_age=int(session_lifetime.total_seconds()),
            secure=True,
            httponly=True,
            samesite="lax",
        )

    predicates: list[ColumnElement[bool]] = []
    if user is not None:
        predicates.append((Checkout.user_id == user.id) & Checkout.is_current)
    if guest is not None:
        predicates.append(Checkout.guest_id == guest.id)
    checkouts = list(
        db.scalars(
            select(Checkout)
            .where(or_(*predicates))
            .order_by(Checkout.id)
            .with_for_update()
        )
    )
    guest_checkout = next((row for row in checkouts if row.guest_id is not None), None)
    member_checkout = next((row for row in checkouts if row.user_id is not None), None)

    if user is not None and guest is not None:
        response.delete_cookie(guest_cookie, secure=True, httponly=True, samesite="lax")
        if guest_checkout is not None:
            if member_checkout is not None:
                member_checkout.is_current = False
                db.flush()
            guest_checkout.user_id = user.id
            guest_checkout.guest_id = None
            return guest_checkout

    checkout = member_checkout or guest_checkout
    if checkout is not None:
        return checkout

    checkout = Checkout(
        user_id=user.id if user is not None else None,
        guest_id=guest.id if user is None and guest is not None else None,
    )
    db.add(checkout)
    db.flush()
    db.add(Cart(checkout_id=checkout.id))
    db.flush()
    return checkout


def locked_cart(db: Database, checkout: Checkout) -> Cart:
    cart = db.get(Cart, checkout.id, with_for_update=True)
    assert cart is not None
    return cart


def check_revision(cart: Cart, expected: int) -> None:
    if cart.revision != expected:
        raise conflict("cart_changed", revision=cart.revision)


def cart_view(db: Database, cart: Cart) -> CartView:
    rows = db.execute(
        select(CartLine, Variant, Bike, Inventory)
        .join(Variant, CartLine.variant_id == Variant.id)
        .join(Bike, Variant.bike_id == Bike.id)
        .outerjoin(Inventory, Inventory.variant_id == Variant.id)
        .where(CartLine.checkout_id == cart.checkout_id)
        .order_by(Variant.sku, Inventory.store_id)
    )
    items: dict[str, CartItem] = {}
    for line, variant, bike, stock in rows:
        if variant.sku not in items:
            items[variant.sku] = CartItem(
                sku=variant.sku,
                size=variant.size,
                finish=variant.finish,
                quantity=line.quantity,
                unit_vnd=variant.price_vnd,
                variant_revision=variant.revision,
                stock=[],
            )
        if stock is not None:
            available = (
                stock.on_hand - stock.held
                if bike.published and not variant.archived
                else 0
            )
            items[variant.sku].stock.append(
                StoreStock(
                    store_id=stock.store_id,
                    available=available,
                    revision=stock.revision,
                )
            )
    return CartView(
        checkout_id=cart.checkout_id,
        revision=cart.revision,
        server_time=database_time(db),
        lines=list(items.values()),
    )


@router.get("/cart")
def get_cart(request: Request, response: Response, db: Database) -> CartView:
    with db.begin():
        checkout = active_checkout(request, response, db)
        return cart_view(db, locked_cart(db, checkout))


def edit_line(
    sku: str,
    revision: int,
    quantity: int,
    request: Request,
    response: Response,
    db: Database,
) -> CartView:
    with db.begin():
        cart = locked_cart(db, active_checkout(request, response, db))
        check_revision(cart, revision)
        variant = db.scalar(
            select(Variant).where(Variant.sku == sku).with_for_update(read=True)
        )
        if variant is None:
            raise HTTPException(404, detail={"code": "unknown_sku"})
        line = db.get(CartLine, (cart.checkout_id, variant.id))
        if quantity:
            bike = db.get(Bike, variant.bike_id)
            stock = (
                db.scalar(
                    select(func.sum(Inventory.on_hand - Inventory.held)).where(
                        Inventory.variant_id == variant.id
                    )
                )
                or 0
            )
            if (
                variant.archived
                or bike is None
                or not bike.published
                or quantity > stock
            ):
                raise conflict("stock_unavailable", sku=sku, revision=cart.revision)
            if line is None:
                db.add(
                    CartLine(
                        checkout_id=cart.checkout_id,
                        variant_id=variant.id,
                        quantity=quantity,
                    )
                )
                cart.revision += 1
            elif line.quantity != quantity:
                line.quantity = quantity
                cart.revision += 1
        elif line is not None:
            db.delete(line)
            cart.revision += 1
        db.flush()
        return cart_view(db, cart)


@router.put("/cart/lines/{sku}", dependencies=[Depends(require_origin)])
def set_line(
    sku: Sku, data: CartEdit, request: Request, response: Response, db: Database
) -> CartView:
    return edit_line(sku, data.revision, data.quantity, request, response, db)


@router.delete("/cart/lines/{sku}", dependencies=[Depends(require_origin)])
def delete_line(
    sku: Sku,
    revision: Annotated[int, Field(gt=0)],
    request: Request,
    response: Response,
    db: Database,
) -> CartView:
    return edit_line(sku, revision, 0, request, response, db)


@router.post("/quotes", status_code=201, dependencies=[Depends(require_origin)])
def create_quote(
    data: QuoteRequest, request: Request, response: Response, db: Database
) -> QuoteView:
    with db.begin():
        checkout = active_checkout(request, response, db)
        if checkout.id != data.checkout_id:
            raise HTTPException(404, detail={"code": "checkout_not_found"})
        cart = locked_cart(db, checkout)
        check_revision(cart, data.revision)
        if db.get(Store, data.pickup_store_id) is None:
            raise HTTPException(422, detail={"code": "unknown_store"})
        snapshot = cart_view(db, cart)
        if not snapshot.lines:
            raise conflict("cart_empty", revision=cart.revision)
        now = snapshot.server_time
        today = now.astimezone(local_time).date()
        rate = latest_rate(db, today) if data.locale == "en" else None
        if data.locale == "en" and rate is None:
            raise HTTPException(
                503,
                detail={"code": "exchange_rate_unavailable"},
                headers={"Retry-After": "60"},
            )

        allocations = []
        for item in snapshot.lines:
            remaining = item.quantity
            unit_minor = charge_minor(item.unit_vnd, rate)
            for stock in sorted(
                item.stock,
                key=lambda stock: (
                    stock.store_id != data.pickup_store_id,
                    stock.store_id,
                ),
            ):
                quantity = min(remaining, stock.available)
                if quantity:
                    allocations.append(
                        Allocation(
                            sku=item.sku,
                            store_id=stock.store_id,
                            quantity=quantity,
                            unit_minor=unit_minor,
                        )
                    )
                    remaining -= quantity
            if remaining:
                raise conflict(
                    "stock_unavailable", sku=item.sku, revision=cart.revision
                )

        quote = Quote(
            checkout_id=cart.checkout_id,
            cart_revision=cart.revision,
            rate_id=rate.id if rate is not None else None,
            expires_at=now + timedelta(minutes=10),
            snapshot={},
        )
        db.add(quote)
        db.flush()
        view = QuoteView(
            quote_id=quote.id,
            checkout_id=checkout.id,
            cart_revision=cart.revision,
            server_time=now,
            expires_at=quote.expires_at,
            currency="USD" if data.locale == "en" else "VND",
            rate_id=quote.rate_id,
            rate_stale=rate is not None and rate.effective_on < today,
            pickup_store_id=data.pickup_store_id,
            transfer_days=(3, 5)
            if any(item.store_id != data.pickup_store_id for item in allocations)
            else None,
            allocations=allocations,
            total_minor=sum(item.quantity * item.unit_minor for item in allocations),
        )
        quote.snapshot = {
            "principal": str(checkout.user_id or checkout.guest_id),
            "request": data.model_dump(mode="json"),
            "cart": snapshot.model_dump(mode="json"),
            "quote": view.model_dump(mode="json"),
        }
        return view
