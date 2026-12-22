from datetime import date, datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import String, cast, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from starlette.routing import NoMatchFound

from tori.auth import require_origin
from tori.checkout import CartView, QuoteView, conflict, lock_guest, lock_login_user
from tori.db import Database
from tori.models import (
    Appointment,
    Booking,
    BookingUnit,
    DeliveryCoverage,
    DeliveryLocality,
    FitNotice,
    HardwareFitEvidence,
    Order,
    OrderClaim,
    OrderHistory,
    OrderLine,
    OrderUnit,
    Payment,
    PickupSlot,
    Refund,
    Shipment,
    ShippingWeightBand,
    Store,
    Transfer,
    User,
)
from tori.order_access import grant_cookie, has_grant
from tori.orders import (
    CashPaymentView,
    cash_view,
    expire_due,
    lock_units,
    locked_order,
    queue,
    restore_stock,
    view,
)
from tori.rates import database_time
from tori.workshop import earliest_pickup, has_dependent_work, occupied, slot_available

router = APIRouter()
mutation = [Depends(require_origin)]


class ShipmentView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    store_id: int
    status: str
    promised_on: date
    tracking: str | None
    shipped_at: datetime | None
    delivered_at: datetime | None
    cash_delivery_attempts: int


class TransferView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    source_store_id: int
    destination_store_id: int
    status: str
    sent_at: datetime | None
    received_at: datetime | None


class UnitView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    line_id: UUID
    shipment_id: UUID | None
    pickup_store_id: int | None
    transfer_id: UUID | None
    gross_minor: int
    discount_minor: int
    net_minor: int
    disposition: str


class LineView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    sku: str
    name: str
    size: str | None
    finish: str | None
    quantity: int
    unit_minor: int


class BookingView(BaseModel):
    slot_id: int
    state: str


class PickupView(BookingView):
    starts_at: datetime | None


class WorkshopView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    name: str
    starts_at: datetime
    state: str
    net_minor: int


class RefundView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    amount_minor: int
    status: str
    includes_delivery_fee: bool


class CashRefundView(RefundView):
    id: UUID


class ReturnUnitView(BaseModel):
    unit_id: UUID
    cutoff_at: datetime
    change_of_mind: bool


class ReturnClaimView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    unit_id: UUID
    status: str
    requested_at: datetime


class AftercareView(BaseModel):
    cancel_pickup: bool = False
    cancel_shipment_ids: list[UUID] = Field(default_factory=list)
    return_units: list[ReturnUnitView] = Field(default_factory=list)
    return_claims: list[ReturnClaimView] = Field(default_factory=list)


class OrderDetail(BaseModel):
    id: UUID
    state: str
    revision: int
    server_time: datetime
    deadline: datetime
    currency: str
    total_minor: int
    cash: CashPaymentView | None
    fee_minor: int
    discount_minor: int
    refunds: list["RefundView"]
    shipments: list[ShipmentView]
    transfers: list[TransferView]
    lines: list[LineView]
    units: list[UnitView]
    appointment: PickupView | None
    pickup_store_id: int | None
    pickup_earliest_at: datetime | None
    workshop: list[WorkshopView]
    can_book: bool
    aftercare: AftercareView
    workshop_management: bool


class SlotRequest(BaseModel):
    slot_id: int = Field(gt=0, le=2_147_483_647)
    revision: int = Field(gt=0)


class SlotEdit(BaseModel):
    store_id: int = Field(gt=0, le=2_147_483_647)
    starts_at: datetime
    ends_at: datetime
    capacity: int = Field(ge=0, le=2_147_483_647)
    closed: bool = False


class SlotUpdate(SlotEdit):
    revision: int = Field(gt=0)


class SlotView(SlotUpdate):
    id: int
    available: int


class ZoneEdit(BaseModel):
    lead_days: int = Field(ge=0, le=365)
    service_days: set[Literal[0, 1, 2, 3, 4, 5, 6]] = Field(min_length=1)
    revision: int = Field(ge=0)
    active: bool


class ZoneView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    locality: str
    store_id: int
    lead_days: int
    service_days: list[int]
    revision: int


class WeightBandEdit(BaseModel):
    fee_vnd: int = Field(ge=0, le=9_223_372_036_854_775_807)
    revision: int = Field(ge=0)


class PublicWeightBand(WeightBandEdit):
    model_config = ConfigDict(from_attributes=True)
    max_weight_grams: int


class DispatchRequest(BaseModel):
    tracking: str = Field(min_length=1, max_length=180)


def owner_order(
    db: Database, order_id: UUID, request: Request, *, allow_grant: bool = False
) -> Order:
    user = lock_login_user(request, db)
    guest = lock_guest(request, db)
    principals = {guest.id} if guest else set()
    if user is not None and user.role == "customer":
        principals.add(user.id)
    if not principals and not (allow_grant and request.cookies.get(grant_cookie)):
        raise HTTPException(401, detail={"code": "customer_session_required"})
    order = locked_order(db, order_id)
    if order is not None:
        claim = db.get(OrderClaim, order.id)
        if claim is not None:
            if (
                user is not None
                and user.role == "customer"
                and user.id == claim.user_id
            ):
                return order
        elif order.principal in principals or (
            allow_grant and has_grant(db, request, order.id)
        ):
            return order
    raise HTTPException(404, detail={"code": "order_not_found"})


def staff_user(request: Request, db: Database, *, admin_only: bool = False) -> User:
    user = lock_login_user(request, db)
    if user is None or not (
        user.role == "admin" or user.role == "staff" and not admin_only
    ):
        raise HTTPException(403, detail={"code": "staff_access_required"})
    return user


def require_store(actor: User, store_id: int) -> None:
    if actor.role != "admin" and actor.store_id != store_id:
        raise HTTPException(404, detail={"code": "fulfilment_not_found"})


def staff_order(db: Database, order_id: UUID) -> Order:
    order = locked_order(db, order_id)
    if order is None:
        raise HTTPException(404, detail={"code": "order_not_found"})
    return order


def require_accepted(order: Order) -> None:
    if order.state != "kept":
        raise conflict("order_not_accepted")


def require_fit_cleared(db: Database, unit_ids: set[UUID]) -> None:
    if (
        db.scalar(
            select(Booking.id)
            .join(BookingUnit, BookingUnit.booking_id == Booking.id)
            .join(OrderUnit, OrderUnit.id == BookingUnit.unit_id)
            .outerjoin(FitNotice, FitNotice.booking_id == Booking.id)
            .where(
                OrderUnit.id.in_(unit_ids),
                OrderUnit.disposition == "active",
                FitNotice.resolution.is_(None),
                or_(
                    FitNotice.booking_id.is_not(None),
                    select(HardwareFitEvidence.id)
                    .where(
                        cast(HardwareFitEvidence.id, String) == Booking.fit_pin,
                        HardwareFitEvidence.withdrawn_at.is_not(None),
                    )
                    .exists(),
                ),
            )
            .limit(1)
        )
        is not None
    ):
        raise conflict("fit_withdrawal_unresolved")


def pickup_store(order: Order) -> int | None:
    return QuoteView.model_validate(order.snapshot["quote"]).pickup_store_id


def order_transfers(db: Database, order: Order) -> list[Transfer]:
    return list(
        db.scalars(
            select(Transfer)
            .where(Transfer.order_id == order.id)
            .order_by(Transfer.id)
            .with_for_update()
        )
    )


def pickup_units_active(db: Database, order: Order) -> bool:
    return (
        db.scalar(
            select(OrderUnit.id)
            .join(OrderLine, OrderLine.id == OrderUnit.line_id)
            .where(OrderLine.order_id == order.id, OrderUnit.disposition != "active")
            .limit(1)
        )
        is None
    )


def ready_to_book(transfers: list[Transfer], appointment: Appointment | None) -> bool:
    return (
        bool(transfers)
        and all(transfer.status == "arrived" for transfer in transfers)
        and (appointment is None or appointment.state == "released")
    )


def order_pickup_earliest(db: Database, order: Order, now: datetime) -> datetime:
    cart = CartView.model_validate(order.snapshot["cart"])
    work = db.execute(
        select(Booking.ends_at, Booking.completed_at)
        .where(
            Booking.order_id == order.id,
            Booking.state.in_(("booked", "checked_in", "completed")),
        )
        .where(
            select(BookingUnit.booking_id)
            .where(BookingUnit.booking_id == Booking.id)
            .exists()
        )
    )
    return earliest_pickup(
        now,
        datetime.fromisoformat(order.snapshot["reserved_at"])
        if "reserved_at" in order.snapshot
        else cart.server_time,
        any(item.includes_bike for item in cart.lines),
        [completed or ends for ends, completed in work],
    )


def record(
    db: Database,
    order: Order,
    operation: str,
    actor: UUID,
    now: datetime,
    *,
    details: dict[str, str | int] | None = None,
) -> None:
    order.revision += 1
    db.add(
        OrderHistory(
            order_id=order.id,
            operation=operation,
            actor_id=actor,
            recorded_at=now,
            details=details,
        )
    )


@router.get("/orders/{order_id}")
def get_order(
    order_id: UUID, request: Request, response: Response, db: Database
) -> OrderDetail:
    from tori.aftercare import aftercare_view

    response.headers["Cache-Control"] = "no-store"
    with db.begin():
        order = owner_order(db, order_id, request, allow_grant=True)
        transfers = order_transfers(db, order)
        shipments = list(
            db.scalars(
                select(Shipment)
                .where(Shipment.order_id == order.id)
                .order_by(Shipment.id)
            )
        )
        lines = db.scalars(
            select(OrderLine)
            .where(OrderLine.order_id == order.id)
            .order_by(OrderLine.id)
        ).all()
        units = list(
            db.scalars(
                select(OrderUnit)
                .where(OrderUnit.line_id.in_([line.id for line in lines]))
                .order_by(OrderUnit.line_id, OrderUnit.ordinal)
            )
        )
        appointment = db.get(Appointment, order.id)
        slot = db.get(PickupSlot, appointment.slot_id) if appointment else None
        now = database_time(db)
        quote = QuoteView.model_validate(order.snapshot["quote"])
        try:
            request.app.url_path_for("get_booking", booking_id=order.id)
            workshop_management = True
        except NoMatchFound:
            workshop_management = False
        can_book = (
            order.state == "kept"
            and ready_to_book(transfers, appointment)
            and pickup_units_active(db, order)
        )
        return OrderDetail(
            id=order.id,
            state=view(order, now).state,
            revision=order.revision,
            server_time=now,
            deadline=order.deadline,
            currency=order.currency,
            total_minor=order.total_minor,
            cash=cash_view(db.get(Payment, order.id)),
            fee_minor=quote.fee_minor,
            discount_minor=quote.discount_minor,
            refunds=[
                RefundView.model_validate(refund)
                for refund in db.scalars(
                    select(Refund)
                    .where(Refund.order_id == order.id)
                    .order_by(Refund.id)
                )
            ],
            shipments=[ShipmentView.model_validate(shipment) for shipment in shipments],
            transfers=[TransferView.model_validate(transfer) for transfer in transfers],
            appointment=PickupView(
                slot_id=appointment.slot_id,
                state=appointment.state,
                starts_at=slot.starts_at if slot else None,
            )
            if appointment
            else None,
            pickup_store_id=pickup_store(order),
            workshop=[
                WorkshopView.model_validate(booking)
                for booking in db.scalars(
                    select(Booking)
                    .where(Booking.order_id == order.id)
                    .order_by(Booking.starts_at, Booking.id)
                )
            ],
            lines=[LineView.model_validate(line) for line in lines],
            units=[UnitView.model_validate(unit) for unit in units],
            aftercare=aftercare_view(db, order, shipments, units, appointment, now),
            workshop_management=workshop_management,
            can_book=can_book,
            pickup_earliest_at=order_pickup_earliest(db, order, now)
            if can_book
            else None,
        )


@router.post("/orders/{order_id}/appointments", dependencies=mutation)
def book_appointment(
    order_id: UUID,
    data: SlotRequest,
    request: Request,
    response: Response,
    db: Database,
) -> BookingView:
    response.headers["Cache-Control"] = "no-store"
    expire_due(db.get_bind())
    with db.begin():
        order = owner_order(db, order_id, request, allow_grant=True)
        if order.state != "kept":
            raise conflict("order_not_accepted")
        transfers = order_transfers(db, order)
        appointment = db.get(Appointment, order.id, with_for_update=True)
        if (
            appointment is not None
            and appointment.state == "booked"
            and appointment.slot_id == data.slot_id
        ):
            return BookingView(slot_id=appointment.slot_id, state=appointment.state)
        if order.revision != data.revision:
            raise conflict("order_changed", revision=order.revision)
        if not ready_to_book(transfers, appointment) or not pickup_units_active(
            db, order
        ):
            raise conflict("pickup_not_ready")
        slot = db.get(PickupSlot, data.slot_id, with_for_update=True)
        now = database_time(db)
        earliest = order_pickup_earliest(db, order, now)
        if slot is None or not slot_available(
            db, slot, now, earliest, pickup_store(order)
        ):
            raise conflict("slot_unavailable", revision=order.revision)
        if appointment is None:
            db.add(Appointment(order_id=order.id, slot_id=slot.id, state="booked"))
        else:
            appointment.slot_id = slot.id
            appointment.state = "booked"
        record(db, order, f"book:{order.revision}", order.principal, now)
        return BookingView(slot_id=slot.id, state="booked")


@router.get("/zones")
def zones(db: Database) -> list[ZoneView]:
    rows = db.scalars(
        select(DeliveryCoverage)
        .where(DeliveryCoverage.active)
        .order_by(DeliveryCoverage.locality, DeliveryCoverage.store_id)
    )
    return [ZoneView.model_validate(row) for row in rows]


class StoreView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    code: str
    name_vi: str
    name_en: str


@router.get("/stores")
def stores(db: Database) -> list[StoreView]:
    return [
        StoreView.model_validate(store)
        for store in db.scalars(select(Store).order_by(Store.id))
    ]


@router.get("/pickup-slots")
def pickup_slots(store_id: int, db: Database) -> list[SlotView]:
    if store_id < 1 or store_id > 2_147_483_647:
        raise HTTPException(422, detail={"code": "unknown_store"})
    rows = db.scalars(
        select(PickupSlot)
        .where(
            PickupSlot.store_id == store_id,
            PickupSlot.starts_at > func.clock_timestamp(),
            ~PickupSlot.closed,
        )
        .order_by(PickupSlot.starts_at, PickupSlot.id)
    )
    return [
        SlotView(
            id=slot.id,
            revision=slot.revision,
            store_id=slot.store_id,
            starts_at=slot.starts_at,
            ends_at=slot.ends_at,
            closed=slot.closed,
            capacity=slot.capacity,
            available=max(0, slot.capacity - occupied(db, slot.id)),
        )
        for slot in rows
    ]


def validate_slot(db: Database, data: SlotEdit) -> None:
    if (
        data.starts_at.utcoffset() is None
        or data.ends_at.utcoffset() is None
        or data.starts_at >= data.ends_at
    ):
        raise HTTPException(422, detail={"code": "invalid_slot_window"})
    if db.get(Store, data.store_id) is None:
        raise HTTPException(422, detail={"code": "unknown_store"})


@router.post("/admin/pickup-slots", status_code=201, dependencies=mutation)
def add_slot(data: SlotEdit, request: Request, db: Database) -> SlotView:
    with db.begin():
        staff_user(request, db, admin_only=True)
        validate_slot(db, data)
        slot = PickupSlot(**data.model_dump())
        db.add(slot)
        db.flush()
        return SlotView(
            id=slot.id,
            revision=slot.revision,
            **data.model_dump(),
            available=data.capacity,
        )


@router.put("/admin/zones/{locality}/{store_id}", dependencies=mutation)
def update_coverage(
    locality: str, store_id: int, data: ZoneEdit, request: Request, db: Database
) -> ZoneView:
    if (
        not locality.strip()
        or len(locality) > 128
        or not 1 <= store_id <= 2_147_483_647
    ):
        raise HTTPException(422, detail={"code": "invalid_zone"})
    with db.begin():
        staff_user(request, db, admin_only=True)
        if db.get(Store, store_id) is None:
            raise HTTPException(422, detail={"code": "unknown_store"})
        if data.revision == 0:
            db.execute(
                insert(DeliveryLocality).values(code=locality).on_conflict_do_nothing()
            )
        parent = db.get(DeliveryLocality, locality, with_for_update=True)
        if parent is None:
            raise HTTPException(404, detail={"code": "zone_not_found"})
        route = db.get(DeliveryCoverage, (locality, store_id), with_for_update=True)
        revision = route.revision if route is not None else 0
        if data.revision != revision:
            raise conflict("zone_changed", revision=revision)
        if route is None:
            route = DeliveryCoverage(locality=locality, store_id=store_id)
            db.add(route)
        route.revision = revision + 1
        route.lead_days = data.lead_days
        route.service_days = sorted(data.service_days)
        route.active = data.active
        return ZoneView.model_validate(route)


@router.get("/zones/{locality}/weight-bands")
def get_weight_bands(locality: str, db: Database) -> list[PublicWeightBand]:
    rows = db.scalars(
        select(ShippingWeightBand)
        .where(ShippingWeightBand.locality == locality)
        .order_by(ShippingWeightBand.max_weight_grams)
    )
    return [PublicWeightBand.model_validate(row) for row in rows]


@router.put(
    "/admin/zones/{locality}/weight-bands/{max_weight_grams}", dependencies=mutation
)
def update_weight_band(
    locality: str,
    max_weight_grams: int,
    data: WeightBandEdit,
    request: Request,
    db: Database,
) -> PublicWeightBand:
    if not 1 <= max_weight_grams <= 9_223_372_036_854_775_807:
        raise HTTPException(422, detail={"code": "invalid_weight_band"})
    with db.begin():
        staff_user(request, db, admin_only=True)
        if db.get(DeliveryLocality, locality, with_for_update=True) is None:
            raise HTTPException(404, detail={"code": "zone_not_found"})
        band = db.get(
            ShippingWeightBand, (locality, max_weight_grams), with_for_update=True
        )
        revision = band.revision if band is not None else 0
        if revision != data.revision:
            raise conflict("weight_band_changed", revision=revision)
        if band is None:
            band = ShippingWeightBand(
                locality=locality, max_weight_grams=max_weight_grams
            )
            db.add(band)
        band.fee_vnd = data.fee_vnd
        band.revision = revision + 1
        return PublicWeightBand.model_validate(band)


@router.delete(
    "/admin/zones/{locality}/weight-bands/{max_weight_grams}",
    status_code=204,
    dependencies=mutation,
)
def remove_weight_band(
    locality: str, max_weight_grams: int, revision: int, request: Request, db: Database
) -> Response:
    if not 1 <= max_weight_grams <= 9_223_372_036_854_775_807:
        raise HTTPException(422, detail={"code": "invalid_weight_band"})
    with db.begin():
        staff_user(request, db, admin_only=True)
        if db.get(DeliveryLocality, locality, with_for_update=True) is None:
            raise HTTPException(404, detail={"code": "zone_not_found"})
        band = db.get(
            ShippingWeightBand, (locality, max_weight_grams), with_for_update=True
        )
        if band is None:
            raise HTTPException(404, detail={"code": "weight_band_not_found"})
        if band.revision != revision:
            raise conflict("weight_band_changed", revision=band.revision)
        db.delete(band)
    return Response(status_code=204)


@router.put("/admin/pickup-slots/{slot_id}", dependencies=mutation)
def update_slot(
    slot_id: int, data: SlotUpdate, request: Request, db: Database
) -> SlotView:
    expire_due(db.get_bind())
    with db.begin():
        staff_user(request, db, admin_only=True)
        validate_slot(db, data)
        if not 1 <= slot_id <= 2_147_483_647:
            raise HTTPException(422, detail={"code": "invalid_slot_id"})
        slot = db.get(PickupSlot, slot_id, with_for_update=True)
        if slot is None:
            raise HTTPException(404, detail={"code": "slot_not_found"})
        if slot.revision != data.revision:
            raise conflict("slot_changed", revision=slot.revision)
        count = occupied(db, slot.id)
        if (
            count > data.capacity
            or count
            and (
                data.closed
                or data.store_id != slot.store_id
                or data.starts_at != slot.starts_at
                or data.ends_at != slot.ends_at
            )
        ):
            raise conflict("slot_in_use")
        terms = data.model_dump(exclude={"revision"})
        for field, value in terms.items():
            setattr(slot, field, value)
        slot.revision += 1
        return SlotView(
            id=slot.id, revision=slot.revision, **terms, available=data.capacity - count
        )


def locked_shipment(
    db: Database, order_id: UUID, shipment_id: UUID, actor: User
) -> Shipment:
    shipment = db.get(Shipment, shipment_id, with_for_update=True)
    if shipment is None or shipment.order_id != order_id:
        raise HTTPException(404, detail={"code": "fulfilment_not_found"})
    require_store(actor, shipment.store_id)
    return shipment


@router.post(
    "/admin/orders/{order_id}/shipments/{shipment_id}/dispatch", dependencies=mutation
)
def dispatch(
    order_id: UUID,
    shipment_id: UUID,
    data: DispatchRequest,
    request: Request,
    response: Response,
    db: Database,
) -> ShipmentView:
    response.headers["Cache-Control"] = "no-store"
    with db.begin():
        actor = staff_user(request, db)
        order = staff_order(db, order_id)
        shipment = locked_shipment(db, order_id, shipment_id, actor)
        require_accepted(order)
        if shipment.shipped_at is not None and shipment.tracking == data.tracking:
            return ShipmentView.model_validate(shipment)
        payment = cash_view(db.get(Payment, order.id))
        if payment is not None and database_time(db) >= order.deadline:
            raise conflict("cash_deadline_passed")
        if shipment.status != "preparing":
            raise conflict("shipment_not_dispatchable", revision=order.revision)
        unit_ids = set(
            db.scalars(select(OrderUnit.id).where(OrderUnit.shipment_id == shipment.id))
        )
        require_fit_cleared(db, unit_ids)
        if has_dependent_work(db, unit_ids):
            raise conflict("goods_needed_by_booking")
        now = database_time(db)
        shipment.status = "shipped"
        shipment.tracking = data.tracking
        shipment.shipped_at = now
        record(db, order, f"dispatch:{shipment.id}", actor.id, now)
        return ShipmentView.model_validate(shipment)


@router.post(
    "/admin/orders/{order_id}/shipments/{shipment_id}/deliver", dependencies=mutation
)
def deliver(
    order_id: UUID,
    shipment_id: UUID,
    request: Request,
    response: Response,
    db: Database,
) -> ShipmentView:
    response.headers["Cache-Control"] = "no-store"
    with db.begin():
        actor = staff_user(request, db)
        order = staff_order(db, order_id)
        shipment = locked_shipment(db, order_id, shipment_id, actor)
        require_accepted(order)
        if cash_view(db.get(Payment, order.id)) is not None:
            raise conflict("cash_confirmation_required")
        if shipment.status == "delivered":
            return ShipmentView.model_validate(shipment)
        if shipment.status != "shipped":
            raise conflict("shipment_not_deliverable", revision=order.revision)
        now = database_time(db)
        shipment.status = "delivered"
        shipment.delivered_at = now
        record(db, order, f"deliver:{shipment.id}", actor.id, now)
        return ShipmentView.model_validate(shipment)


@router.post(
    "/admin/orders/{order_id}/transfers/{transfer_id}/{action}", dependencies=mutation
)
def transfer_action(
    order_id: UUID,
    transfer_id: UUID,
    action: Literal["dispatch", "receive"],
    request: Request,
    response: Response,
    db: Database,
) -> TransferView:
    response.headers["Cache-Control"] = "no-store"
    with db.begin():
        actor = staff_user(request, db)
        order = staff_order(db, order_id)
        transfers = order_transfers(db, order)
        transfer = next((row for row in transfers if row.id == transfer_id), None)
        if transfer is None:
            raise HTTPException(404, detail={"code": "fulfilment_not_found"})
        now = database_time(db)
        if action == "dispatch":
            require_store(actor, transfer.source_store_id)
            require_accepted(order)
            if transfer.sent_at is None:
                if transfer.status != "allocated":
                    raise conflict("transfer_not_dispatchable")
                transfer.sent_at = now
                transfer.status = "in_transit"
                record(db, order, f"transfer_dispatch:{transfer.id}", actor.id, now)
        else:
            require_store(actor, transfer.destination_store_id)
            require_accepted(order)
            if transfer.received_at is None:
                if transfer.status != "in_transit":
                    raise conflict("transfer_not_receivable")
                transfer.received_at = now
                transfer.received_by = actor.id
                transfer.status = "arrived"
                record(db, order, f"transfer_receive:{transfer.id}", actor.id, now)
                deferred = [
                    (unit, variant, transfer.destination_store_id)
                    for unit, variant in lock_units(db, order)
                    if unit.transfer_id == transfer.id
                    and unit.disposition == "awaiting_receipt"
                ]
                restore_stock(db, order, f"cancelled_arrival:{transfer.id}", deferred)
                if all(
                    row.status == "arrived" for row in transfers
                ) and pickup_units_active(db, order):
                    queue(db, order, "invite_pickup")
        return TransferView.model_validate(transfer)


@router.post("/admin/orders/{order_id}/collect", dependencies=mutation)
def collect(
    order_id: UUID, request: Request, response: Response, db: Database
) -> BookingView:
    response.headers["Cache-Control"] = "no-store"
    with db.begin():
        actor = staff_user(request, db)
        order = staff_order(db, order_id)
        store_id = pickup_store(order)
        if store_id is None:
            raise HTTPException(404, detail={"code": "fulfilment_not_found"})
        require_store(actor, store_id)
        require_accepted(order)
        if cash_view(db.get(Payment, order.id)) is not None:
            raise conflict("cash_confirmation_required")
        appointment = db.get(Appointment, order.id, with_for_update=True)
        if appointment is None or appointment.state not in ("booked", "collected"):
            raise conflict("pickup_not_ready")
        if appointment.state == "booked":
            complete_pickup(db, order, appointment)
            record(db, order, "collect", actor.id, database_time(db))
        return BookingView(slot_id=appointment.slot_id, state=appointment.state)


def complete_pickup(db: Database, order: Order, appointment: Appointment) -> None:
    unit_ids = {unit.id for unit, _ in lock_units(db, order)}
    require_fit_cleared(db, unit_ids)
    if has_dependent_work(db, unit_ids):
        raise conflict("goods_needed_by_booking")
    db.get(PickupSlot, appointment.slot_id, with_for_update=True)
    appointment.state = "collected"
