from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import (
    BaseModel,
    ConfigDict,
    FiniteFloat,
    StringConstraints,
    ValidationError,
)
from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from tori.catalogue import media_view, variant_media_id
from tori.checkout import (
    CartItem,
    CartView,
    QuoteRequest,
    StoreStock,
    active_checkout,
    cart_view,
    check_revision,
    conflict,
    locked_cart,
    quote_rate,
    quote_view,
)
from tori.db import Database as SessionDep
from tori.discounts import load_discounts
from tori.fulfilment import require_accepted, require_store, staff_order, staff_user
from tori.hardware_fit import Check, Interface, active_variants, check_hardware
from tori.models import (
    Booking,
    BookingUnit,
    Cart,
    CartLine,
    Checkout,
    FitNotice,
    HandoverEvent,
    Inventory,
    Order,
    OrderClaim,
    OrderHistory,
    OrderLine,
    OrderUnit,
    PartHotspot,
    Product,
    ProductMedia,
    ReturnClaim,
    Service,
    Shipment,
    Store,
    Variant,
)
from tori.order_access import customer, mutation
from tori.rates import database_time

router = APIRouter()
TextValue = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
]


class Entry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    bike_unit_id: UUID
    unit_id: UUID
    previous: int
    kind: Literal["inspection", "installed", "loose", "service", "replacement"]
    position: TextValue | None = None
    booking_id: UUID | None = None
    substitute_sku: TextValue | None = None
    substitute_lot: TextValue | None = None
    consent_reference: TextValue | None = None


def missing() -> HTTPException:
    return HTTPException(404, detail={"code": "bike_not_found"})


def received(db: Session, order: Order, unit: OrderUnit) -> datetime | None:
    if unit.shipment_id:
        return db.scalar(
            select(Shipment.delivered_at).where(
                Shipment.id == unit.shipment_id,
                Shipment.order_id == order.id,
                Shipment.status == "delivered",
            )
        )
    return db.scalar(
        select(OrderHistory.recorded_at).where(
            OrderHistory.order_id == order.id, OrderHistory.operation == "collect"
        )
    )


def revision(order: Order, line: OrderLine) -> int | None:
    return next(
        (
            item.get("variant_revision")
            for item in order.snapshot.get("cart", {}).get("lines", [])
            if item["sku"] == line.sku
        ),
        None,
    )


def events(db: Session, bike: UUID) -> list[HandoverEvent]:
    return list(
        db.scalars(
            select(HandoverEvent)
            .where(HandoverEvent.bike_unit_id == bike)
            .order_by(HandoverEvent.id)
        )
    )


def pending(db: Session, unit_id: UUID) -> bool:
    return (
        db.scalar(
            select(ReturnClaim.id).where(
                ReturnClaim.unit_id == unit_id,
                ReturnClaim.status.in_(
                    ["requested", "approved", "received", "completed"]
                ),
            )
        )
        is not None
    )


@router.post(
    "/admin/orders/{order_id}/handover", dependencies=mutation, status_code=201
)
def append(
    order_id: UUID, data: Entry, request: Request, db: SessionDep
) -> dict[str, int]:
    with db.begin():
        actor = staff_user(request, db)
        order = staff_order(db, order_id)
        rows = {
            u.id: (u, l)
            for u, l in db.execute(
                select(OrderUnit, OrderLine)
                .join(OrderLine)
                .where(
                    OrderLine.order_id == order_id,
                    OrderUnit.id.in_([data.bike_unit_id, data.unit_id]),
                )
            )
        }
        if rows.keys() != {data.bike_unit_id, data.unit_id}:
            raise missing()
        bike, host = rows[data.bike_unit_id]
        unit, line = rows[data.unit_id]
        store = bike.pickup_store_id or bike.source_store_id
        require_store(actor, store)
        if host.size is None or (unit.pickup_store_id or unit.source_store_id) != store:
            raise missing()
        require_accepted(order)
        for u, _ in rows.values():
            if (
                u.disposition != "active"
                or not received(db, order, u)
                or pending(db, u.id)
            ):
                raise conflict("unit_unavailable")
        if unit.id != bike.id and (
            line.size is not None
            or db.scalar(
                select(HandoverEvent.id).where(
                    HandoverEvent.unit_id == unit.id,
                    HandoverEvent.bike_unit_id != bike.id,
                )
            )
        ):
            raise conflict("unit_already_assigned")
        history = events(db, bike.id)
        if data.previous != (history[-1].id if history else 0):
            raise conflict("handover_changed")
        if (data.kind == "installed") != (data.position is not None) or (
            data.kind == "service"
        ) != (data.booking_id is not None):
            raise conflict("invalid_evidence")
        if data.kind in ("loose", "installed") and line.size is not None:
            raise conflict("item_required")
        if data.kind == "inspection" and unit.id != bike.id:
            raise conflict("bike_required")
        facts = data.model_dump(
            mode="json",
            exclude={"previous", "unit_id", "bike_unit_id", "consent_reference"},
        )
        facts.update(sku=line.sku, revision=revision(order, line), lot=unit.lot)
        if data.booking_id:
            booking = db.scalar(
                select(Booking)
                .join(BookingUnit)
                .where(
                    Booking.id == data.booking_id,
                    BookingUnit.unit_id == unit.id,
                    Booking.order_id == order.id,
                    Booking.store_id == store,
                    Booking.completed_at.is_not(None),
                )
            )
            if not booking:
                raise missing()
            facts.update(
                service=booking.name, service_revision=booking.service_revision
            )
        substitution = (
            data.substitute_sku,
            data.substitute_lot,
            data.consent_reference,
        )
        if any(substitution) or data.kind == "replacement":
            if not all(substitution) or data.kind not in (
                "replacement",
                "installed",
                "loose",
            ):
                raise conflict("consent_required")
            actual = db.scalar(
                select(Variant).where(Variant.sku == data.substitute_sku)
            )
            if not actual or (actual.size is None) != (line.size is None):
                raise missing()
            facts.update(
                revision=actual.revision,
                lot=data.substitute_lot,
                sku=actual.sku,
                consent_reference=data.consent_reference,
            )
        event = HandoverEvent(
            bike_unit_id=bike.id,
            unit_id=unit.id,
            actor_id=actor.id,
            store_id=store,
            facts=facts,
        )
        db.add(event)
        db.flush()
        return {"id": event.id}


def owned_orders(user_id: UUID) -> Select[tuple[Order]]:
    return (
        select(Order)
        .outerjoin(OrderClaim)
        .where(
            func.coalesce(OrderClaim.user_id, Order.principal) == user_id,
            Order.state == "kept",
        )
        .order_by(Order.id)
        .with_for_update(of=Order)
    )


def card(
    db: Session, order: Order, bike: OrderUnit, line: OrderLine, when: datetime
) -> dict[str, Any]:
    media = db.get(ProductMedia, line.media_id) if line.media_id else None
    history = events(db, bike.id)
    ids = {bike.id, *(event.unit_id for event in history)}
    returns = list(
        db.execute(
            select(ReturnClaim.unit_id, ReturnClaim.status, ReturnClaim.requested_at)
            .where(ReturnClaim.unit_id.in_(ids))
            .order_by(ReturnClaim.requested_at)
        ).mappings()
    )
    notices = list(
        db.execute(
            select(FitNotice.reason, FitNotice.withdrawn_at)
            .join(BookingUnit, BookingUnit.booking_id == FitNotice.booking_id)
            .where(BookingUnit.unit_id.in_(ids))
            .distinct()
        ).mappings()
    )
    return {
        "order_id": order.id,
        "bike_unit_id": bike.id,
        "ordinal": bike.ordinal,
        "name": line.name,
        "sku": line.sku,
        "size": line.size,
        "finish": line.finish,
        "lot": bike.lot,
        "revision": revision(order, line),
        "received_at": when,
        "active": bike.disposition == "active",
        "media": media_view(media) if media and media.photo_reviewed_at else None,
        "events": [
            dict(
                id=e.id,
                unit_id=e.unit_id,
                recorded_at=e.recorded_at,
                store_id=e.store_id,
                **{k: v for k, v in e.facts.items() if k != "consent_reference"},
            )
            for e in history
        ],
        "returns": [dict(row) for row in returns],
        "notices": [dict(row) for row in notices],
    }


def cards(db: Session, order: Order, active: bool) -> list[dict[str, Any]]:
    result = []
    for bike, line in db.execute(
        select(OrderUnit, OrderLine)
        .join(OrderLine)
        .where(OrderLine.order_id == order.id, OrderLine.size.is_not(None))
        .order_by(OrderLine.id, OrderUnit.ordinal)
    ):
        when = received(db, order, bike)
        if when and (not active or bike.disposition == "active"):
            result.append(card(db, order, bike, line, when))
    return result


@router.get("/orders/{order_id}/handover")
def handover(order_id: UUID, request: Request, db: SessionDep) -> list[dict[str, Any]]:
    order = db.scalar(
        owned_orders(customer(request, db).id).where(Order.id == order_id)
    )
    if not order:
        raise missing()
    return cards(db, order, False)


@router.get("/me/bikes")
def bikes(request: Request, db: SessionDep) -> list[dict[str, Any]]:
    return [
        bike
        for order in db.scalars(owned_orders(customer(request, db).id))
        for bike in cards(db, order, True)
    ]


def owned_bike(
    db: Session, user_id: UUID, target: UUID
) -> tuple[Order, OrderUnit, OrderLine]:
    pair = db.execute(
        select(OrderUnit, OrderLine)
        .join(OrderLine)
        .where(OrderUnit.id == target, OrderLine.size.is_not(None))
    ).one_or_none()
    if not pair:
        raise missing()
    bike, line = pair
    order = db.scalar(owned_orders(user_id).where(Order.id == line.order_id))
    if not order:
        raise missing()
    db.refresh(bike)
    if (
        bike.disposition != "active"
        or not received(db, order, bike)
        or pending(db, bike.id)
    ):
        raise missing()
    return order, bike, line


class Point(BaseModel):
    en: TextValue
    vi: TextValue
    interface: Interface
    position: tuple[FiniteFloat, FiniteFloat, FiniteFloat] | None = None
    dimension: TextValue | None = None
    skus: list[TextValue]
    services: list[TextValue]


def parts(
    db: Session,
    host: Variant,
    version: int | None,
    media_id: int | None,
    lot: str | None,
    history: list[HandoverEvent] | None,
    locale: Literal["vi", "en"],
) -> list[dict[str, Any]]:
    if not media_id or not version:
        return []
    media = db.get(ProductMedia, media_id)
    if not media or not media.photo_reviewed_at or media.product_id != host.product_id:
        return []
    result = []
    for row in db.scalars(
        select(PartHotspot)
        .where(
            PartHotspot.variant_id == host.id,
            PartHotspot.revision == version,
            PartHotspot.media_id == media_id,
            PartHotspot.reviewed_at.is_not(None),
        )
        .order_by(PartHotspot.id)
    ):
        try:
            point = Point.model_validate(row.details)
        except ValidationError:
            continue
        options = []
        for item in db.scalars(
            active_variants()
            .where(Variant.sku.in_(point.skus), Variant.bike_id.is_(None))
            .order_by(Variant.sku)
        ):
            lots = set(
                db.scalars(
                    select(Inventory.lot).where(
                        Inventory.variant_id == item.id,
                        Inventory.on_hand > Inventory.held,
                    )
                )
            )
            hosts = (
                {lot}
                if lot
                else set(
                    db.scalars(
                        select(Inventory.lot).where(
                            Inventory.variant_id == host.id,
                            Inventory.on_hand > Inventory.held,
                        )
                    )
                )
            )
            status = "unknown"
            reason = "inspection_required"
            if history is not None and any(
                e.facts["kind"] == "installed"
                and e.facts["position"] == point.interface
                for e in history
            ):
                status, reason = "does_not_fit", "occupied"
            elif (
                point.dimension
                and host.revision == version
                and len(lots) == len(hosts) == 1
                and (
                    history is None
                    or (
                        any(e.facts["kind"] == "inspection" for e in history)
                        and all(
                            e.facts["kind"] in ("inspection", "loose") for e in history
                        )
                    )
                )
            ):
                decision = check_hardware(
                    db,
                    Check(
                        host_sku=host.sku,
                        attachment_sku=item.sku,
                        interface=point.interface,
                        host_lot=next(iter(hosts)),
                        attachment_lot=next(iter(lots)),
                    ),
                )
                status, reason = decision.result, decision.reason
            options.append(
                {
                    "sku": item.sku,
                    "result": status,
                    "reason": reason,
                    "available": bool(lots and item.price_vnd),
                    "previews": preview_item(db, item, locale)
                    if lots and item.price_vnd
                    else [],
                }
            )
        services = [
            {"code": s.code, "en": s.name_en, "vi": s.name_vi}
            for s in db.scalars(select(Service).where(Service.code.in_(point.services)))
        ]
        result.append(
            {
                "id": row.id,
                "en": point.en,
                "vi": point.vi,
                "dimension": point.dimension,
                "interface": point.interface,
                "position": point.position if media.reviewed_at else None,
                "options": options,
                "services": services,
            }
        )
    return result


@router.get("/products/{slug}/parts")
def product_parts(
    slug: str, sku: str, db: SessionDep, locale: Literal["vi", "en"] = "vi"
) -> list[dict[str, Any]]:
    host = db.scalar(
        active_variants().where(
            Product.slug == slug, Variant.sku == sku, Variant.bike_id.is_not(None)
        )
    )
    if not host:
        raise missing()
    media_id = db.scalar(
        select(variant_media_id).select_from(Variant).where(Variant.id == host.id)
    )
    return parts(db, host, host.revision, media_id, None, None, locale)


@router.get("/me/bikes/{target}/parts")
def bike_parts(
    target: UUID, request: Request, db: SessionDep, locale: Literal["vi", "en"] = "vi"
) -> list[dict[str, Any]]:
    order, bike, line = owned_bike(db, customer(request, db).id, target)
    host = db.get(Variant, line.variant_id)
    if not host:
        raise missing()
    return parts(
        db,
        host,
        revision(order, line),
        line.media_id,
        bike.lot,
        events(db, bike.id),
        locale,
    )


class Addition(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: int
    sku: TextValue
    loose: Literal[True]


@router.post("/me/bikes/{target}/items", dependencies=mutation, status_code=201)
def add_item(
    target: UUID, data: Addition, request: Request, response: Response, db: SessionDep
) -> CartView:
    with db.begin():
        user = customer(request, db)
        checkout = active_checkout(request, response, db)
        cart = locked_cart(db, checkout)
        check_revision(cart, data.revision)
        owned_bike(db, user.id, target)
        prior = db.scalar(
            select(Order.state).where(
                Order.checkout_id == checkout.id,
                Order.state.in_(["pending", "checking", "kept"]),
            )
        )
        if prior == "kept":
            checkout.is_current = False
            db.flush()
            checkout = Checkout(user_id=user.id)
            db.add(checkout)
            db.flush()
            cart = Cart(checkout_id=checkout.id)
            db.add(cart)
            db.flush()
        elif prior:
            raise conflict("payment_unresolved")
        item = db.scalar(
            active_variants()
            .where(Variant.sku == data.sku, Variant.bike_id.is_(None))
            .with_for_update(read=True)
        )
        if (
            not item
            or not item.price_vnd
            or not db.scalar(
                select(Inventory.store_id).where(
                    Inventory.variant_id == item.id, Inventory.on_hand > Inventory.held
                )
            )
        ):
            raise conflict("stock_unavailable")
        if db.get(CartLine, (checkout.id, item.id)):
            raise conflict("item_already_in_cart")
        db.add(
            CartLine(
                checkout_id=checkout.id,
                variant_id=item.id,
                quantity=1,
                bike_unit_id=target,
            )
        )
        cart.revision += 1
        db.flush()
        return cart_view(db, cart)


def preview_item(
    db: Session, item: Variant, locale: Literal["vi", "en"]
) -> list[dict[str, Any]]:
    """Project one loose replacement without creating a checkout or reserving stock."""
    now = database_time(db)
    try:
        rate = quote_rate(db, locale, now)
    except HTTPException as error:
        if error.status_code == 503:
            return []
        raise
    stocks: dict[int, StoreStock] = {}
    for row in db.scalars(
        select(Inventory)
        .where(Inventory.variant_id == item.id)
        .order_by(Inventory.store_id, Inventory.lot)
    ):
        stock = stocks.setdefault(
            row.store_id, StoreStock(store_id=row.store_id, available=0, revision=0)
        )
        stock._lots[row.lot] = row.on_hand - row.held
        stock.available += row.on_hand - row.held
        stock.revision += row.revision
    line = CartItem(
        sku=item.sku,
        quantity=1,
        size=item.size,
        finish=item.finish,
        options=item.options,
        unit_vnd=item.price_vnd,
        variant_id=item.id,
        variant_revision=item.revision,
        weight_grams=item.weight_grams,
        includes_bike=False,
        stock=list(stocks.values()),
    )
    cart = CartView(checkout_id=UUID(int=0), revision=1, server_time=now, lines=[line])
    result = []
    for store in db.scalars(select(Store).order_by(Store.id)):
        request = QuoteRequest(
            checkout_id=cart.checkout_id,
            revision=1,
            locale=locale,
            pickup_store_id=store.id,
        )
        offer = quote_view(request, cart, rate, [], [], load_discounts(db, []), now, [])
        result.append(
            {
                "store": store.name_vi if locale == "vi" else store.name_en,
                "total_minor": offer.total_minor,
                "currency": offer.currency,
                "transfer": offer.transfer_days,
            }
        )
    return result
