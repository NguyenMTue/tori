from datetime import date, datetime, time, timedelta
from itertools import pairwise
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Path, Query, Request, Response
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field
from sqlalchemy import String, cast, func, select
from sqlalchemy.dialects.postgresql import insert

from tori.aftercare import capture_for_refund, reserve_refund
from tori.checkout import CartRevision, conflict
from tori.db import Database
from tori.fulfilment import (
    mutation,
    owner_order,
    record,
    require_accepted,
    require_store,
    staff_order,
    staff_user,
)
from tori.hardware_fit import fit_pairs
from tori.models import (
    Appointment,
    Booking,
    BookingUnit,
    FitNotice,
    HardwareFitEvidence,
    OrderLine,
    OrderUnit,
    PickupSlot,
    Refund,
    Service,
    Shipment,
    Store,
    WorkshopDay,
)
from tori.orders import lock_variants
from tori.rates import database_time, local_time
from tori.workshop import (
    FittedReturnTerms,
    capacity_states,
    day_key,
    fits,
    goods_ready,
    lock_days,
    minutes,
    no_show_fee,
    pinned_fit_valid,
    within_day,
)

router = APIRouter()
CustomerAction = Literal["cancel", "reschedule", "accept-loose"]
StaffAction = Literal[
    "cancel",
    "reschedule",
    "check-in",
    "complete",
    "no-show",
    "correct",
    "record-fit-remedy",
]


class ServiceView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    code: str
    name_en: str
    name_vi: str
    minutes: int
    price_vnd: int
    assessment: bool
    revision: int


class ServiceCatalogue(BaseModel):
    services: list[ServiceView]
    fitted_return_terms: FittedReturnTerms = Field(default_factory=FittedReturnTerms)


Interval = tuple[int, int]


class WorkshopDayEdit(BaseModel):
    revision: int = Field(ge=0)
    intervals: list[Interval] = Field(max_length=48)


class WorkshopAvailability(BaseModel):
    store_id: int
    day: date
    revision: int
    service: str
    service_revision: int
    server_time: datetime
    starts_at: list[datetime]


@router.get("/services")
def list_services(db: Database) -> ServiceCatalogue:
    return ServiceCatalogue(
        services=[
            ServiceView.model_validate(service)
            for service in db.scalars(select(Service).order_by(Service.code))
        ]
    )


def day_bookings(db: Database, store_id: int, day: date) -> list[Booking]:
    return list(
        db.scalars(
            select(Booking).where(
                Booking.store_id == store_id,
                Booking.day == day,
                Booking.state.in_(capacity_states),
            )
        )
    )


@router.get("/workshop/availability")
def workshop_availability(
    store_id: Annotated[int, Query(gt=0, le=2_147_483_647)],
    day: date,
    service: Annotated[str, Query(min_length=1, max_length=80)],
    response: Response,
    db: Database,
) -> WorkshopAvailability:
    response.headers["Cache-Control"] = "no-store"
    if db.get(Store, store_id) is None:
        raise HTTPException(404, detail={"code": "unknown_store"})
    option = db.get(Service, service)
    if option is None:
        raise HTTPException(404, detail={"code": "service_unavailable"})
    calendar = db.get(WorkshopDay, (store_id, day))
    now = database_time(db)
    starts = []
    if calendar is not None:
        booked = day_bookings(db, store_id, day)
        midnight = datetime.combine(day, time.min, local_time)
        duration = timedelta(minutes=option.minutes)
        used = sum(minutes(booking.starts_at, booking.ends_at) for booking in booked)
        if used + option.minutes <= 240:
            for opens, closes in calendar.intervals:
                for offset in range(opens, closes - option.minutes + 1, 15):
                    start = midnight + timedelta(minutes=offset)
                    end = start + duration
                    if start > now and all(
                        end <= booking.starts_at or start >= booking.ends_at
                        for booking in booked
                    ):
                        starts.append(start)
    return WorkshopAvailability(
        store_id=store_id,
        day=day,
        revision=calendar.revision if calendar else 0,
        service=service,
        service_revision=option.revision,
        server_time=now,
        starts_at=starts,
    )


@router.put("/admin/workshop/days/{store_id}/{day}", dependencies=mutation)
def edit_workshop_day(
    store_id: Annotated[int, Path(gt=0, le=2_147_483_647)],
    day: date,
    data: WorkshopDayEdit,
    request: Request,
    response: Response,
    db: Database,
) -> WorkshopDayEdit:
    response.headers["Cache-Control"] = "no-store"
    with db.begin():
        staff_user(request, db, admin_only=True)
        if db.get(Store, store_id) is None:
            raise HTTPException(404, detail={"code": "unknown_store"})
        intervals = sorted(data.intervals)
        if any(
            not 0 <= opens < closes <= 1440 or opens % 15 or closes % 15
            for opens, closes in intervals
        ) or any(end > start for (_, end), (start, _) in pairwise(intervals)):
            raise HTTPException(422, detail={"code": "invalid_workshop_intervals"})
        if data.revision == 0:
            created = db.scalar(
                insert(WorkshopDay)
                .values(store_id=store_id, day=day, intervals=intervals)
                .on_conflict_do_nothing()
                .returning(WorkshopDay.revision)
            )
            if created is not None:
                return WorkshopDayEdit(revision=created, intervals=intervals)
        calendar = db.get(WorkshopDay, (store_id, day), with_for_update=True)
        revision = calendar.revision if calendar else 0
        if calendar is None or revision != data.revision:
            raise conflict("workshop_day_changed", revision=revision)
        calendar.intervals = [list(interval) for interval in intervals]
        if any(
            not within_day(calendar, booking.starts_at, booking.ends_at)
            for booking in day_bookings(db, store_id, day)
        ):
            raise conflict("workshop_day_has_bookings", revision=revision)
        calendar.revision += 1
        return WorkshopDayEdit(revision=calendar.revision, intervals=intervals)


class BookingAction(CartRevision):
    starts_at: AwareDatetime | None = None
    reason: str | None = Field(default=None, min_length=1, max_length=1000)
    fitted_unit_ids: list[UUID] = Field(default_factory=list, max_length=100)
    confirmed_not_fitted: bool = False
    confirmed_safe_clearance: bool = False


class FitNoticeView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    evidence_id: int
    withdrawn_at: datetime
    reason: str
    resolution: dict[str, str] | None
    staff_attestation: dict[str, str] | None


class BookingDetail(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    order_id: UUID
    service_code: str
    name: str
    store_id: int
    starts_at: datetime
    ends_at: datetime
    state: str
    revision: int
    gross_minor: int
    discount_minor: int
    net_minor: int
    checked_in_at: datetime | None
    completed_at: datetime | None
    reason: str | None
    no_show_fee_minor: int = 0
    no_show_refund_minor: int = 0
    refund_minor: int = 0
    unit_ids: list[UUID] = Field(default_factory=list)
    fitted_unit_ids: list[UUID] = Field(default_factory=list)
    fit_notice: FitNoticeView | None = None


def booking_detail(
    db: Database, booking: Booking, refund_minor: int = 0
) -> BookingDetail:
    detail = BookingDetail.model_validate(booking)
    detail.no_show_fee_minor = no_show_fee(booking.net_minor)
    detail.no_show_refund_minor = booking.net_minor - detail.no_show_fee_minor
    detail.refund_minor = refund_minor
    notice = db.get(FitNotice, booking.id)
    if notice is not None:
        detail.fit_notice = FitNoticeView.model_validate(notice)
    for link in db.scalars(
        select(BookingUnit)
        .where(BookingUnit.booking_id == booking.id)
        .order_by(BookingUnit.unit_id)
    ):
        detail.unit_ids.append(link.unit_id)
        if link.fitted:
            detail.fitted_unit_ids.append(link.unit_id)
    return detail


def order_for_booking(db: Database, booking_id: UUID) -> UUID:
    order_id = db.scalar(select(Booking.order_id).where(Booking.id == booking_id))
    if order_id is None:
        raise HTTPException(404, detail={"code": "booking_not_found"})
    return order_id


@router.get("/bookings/{booking_id}")
def get_booking(
    booking_id: UUID, request: Request, response: Response, db: Database
) -> BookingDetail:
    response.headers["Cache-Control"] = "no-store"
    with db.begin():
        owner_order(db, order_for_booking(db, booking_id), request, allow_grant=True)
        booking = db.get(Booking, booking_id)
        assert booking is not None
        return booking_detail(db, booking)


def change_booking(
    booking_id: UUID,
    action: CustomerAction | StaffAction,
    data: BookingAction,
    request: Request,
    response: Response,
    db: Database,
    *,
    staff: bool,
) -> BookingDetail:
    response.headers["Cache-Control"] = "no-store"
    with db.begin():
        actor = (
            staff_user(request, db, admin_only=action == "correct") if staff else None
        )
        order_id = order_for_booking(db, booking_id)
        order = (
            staff_order(db, order_id)
            if staff
            else owner_order(
                db, order_id, request, allow_grant=action != "accept-loose"
            )
        )
        require_accepted(order)
        capture = capture_for_refund(db, order)
        booking = db.get(Booking, booking_id, with_for_update=True)
        assert booking is not None
        if actor is not None:
            require_store(actor, booking.store_id)
        if booking.revision != data.revision:
            raise conflict("booking_changed", revision=booking.revision)
        notice = db.get(FitNotice, booking.id)
        unresolved = notice is not None and notice.resolution is None
        if notice is None and booking.fit_pin is not None:
            unresolved = (
                db.scalar(
                    select(HardwareFitEvidence.withdrawn_at).where(
                        cast(HardwareFitEvidence.id, String) == booking.fit_pin
                    )
                )
                is not None
            )
        if unresolved and action in ("reschedule", "check-in", "complete", "no-show"):
            raise conflict("fit_withdrawal_unresolved")

        links = list(
            db.execute(
                select(BookingUnit, OrderUnit)
                .join(OrderUnit)
                .where(BookingUnit.booking_id == booking.id)
                .order_by(OrderUnit.id)
                .with_for_update(of=(BookingUnit, OrderUnit))
            ).tuples()
        )
        keys = {(booking.store_id, booking.day)}
        if data.starts_at is not None:
            keys.add(day_key(booking.store_id, data.starts_at))
        fit_valid = False
        if booking.fit_pin is not None and action in (
            "reschedule",
            "check-in",
            "complete",
        ):
            variants = dict(
                db.execute(
                    select(OrderLine.id, OrderLine.variant_id).where(
                        OrderLine.id.in_(unit.line_id for _, unit in links)
                    )
                )
                .tuples()
                .all()
            )
            variant_ids = set(variants.values())
            lock_variants(db, variant_ids)
            pairs = fit_pairs(db, {booking.fit_pin}, variant_ids)
            fit_valid = pinned_fit_valid(
                booking,
                pairs.get(booking.fit_pin),
                [(variants[unit.line_id], unit) for _, unit in links],
            )
            if not fit_valid:
                raise conflict("workshop_fit_unavailable")
        slot = None
        if links and action == "reschedule":
            appointment = db.get(Appointment, order.id, with_for_update=True)
            if appointment and appointment.state == "booked":
                slot = db.get(PickupSlot, appointment.slot_id, with_for_update=True)
        if links and action in ("reschedule", "check-in", "complete"):
            if any(not goods_ready(unit, booking.store_id) for _, unit in links):
                raise conflict("workshop_goods_unavailable")
            shipment_ids = {
                unit.shipment_id for _, unit in links if unit.shipment_id is not None
            }
            if db.scalar(
                select(Shipment.id)
                .where(Shipment.id.in_(shipment_ids), Shipment.shipped_at.is_not(None))
                .limit(1)
            ):
                raise conflict("workshop_goods_unavailable")
        days = lock_days(db, keys)
        now = database_time(db)
        entitlement = 0
        if action in ("accept-loose", "record-fit-remedy"):
            if notice is None or not unresolved:
                raise conflict("fit_withdrawal_resolution_unavailable")
            fitted_goods = any(link.fitted for link, _ in links)
            if action == "accept-loose":
                if booking.state == "checked_in" or fitted_goods:
                    raise conflict("fit_inspection_required")
                if booking.state == "booked":
                    booking.state = "cancelled_by_customer"
                    entitlement = booking.net_minor
                resolution = "loose_consent"
            else:
                if not data.reason or not data.reason.strip():
                    raise HTTPException(422, detail={"code": "booking_reason_required"})
                fitted = set(data.fitted_unit_ids)
                if data.confirmed_not_fitted and (
                    fitted_goods or data.confirmed_safe_clearance or fitted
                ):
                    raise conflict("fit_remedy_contradictory")
                if fitted and (
                    booking.state != "checked_in" or data.confirmed_safe_clearance
                ):
                    raise conflict("fit_remedy_not_verified")
                if not fitted.issubset({unit.id for _, unit in links}):
                    raise conflict("fitted_units_not_in_booking")
                if data.confirmed_safe_clearance:
                    if (
                        booking.state not in ("completed", "cancelled_by_shop")
                        or not fitted_goods
                    ):
                        raise conflict("fit_remedy_not_verified")
                    resolution = "inspection_and_clearance"
                elif (
                    not fitted
                    and links
                    and all(unit.disposition != "active" for _, unit in links)
                ):
                    resolution = "goods_removed_from_order"
                elif booking.state in ("booked", "checked_in") and (
                    data.confirmed_not_fitted or fitted
                ):
                    assert actor is not None
                    for link, unit in links:
                        if unit.id in fitted:
                            link.fitted = True
                    booking.state = "cancelled_by_shop"
                    entitlement = booking.net_minor
                    notice.staff_attestation = {
                        "kind": "fitting_halted" if fitted else "confirmed_not_fitted",
                        "actor_id": str(actor.id),
                        "recorded_at": now.isoformat(),
                        "reason": data.reason.strip(),
                    }
                    resolution = None
                else:
                    raise conflict("fit_remedy_not_verified")
            if resolution is not None:
                notice.resolution = {
                    "kind": resolution,
                    "actor_id": str(actor.id if actor else order.principal),
                    "recorded_at": now.isoformat(),
                    "reason": data.reason.strip() if data.reason else "",
                }
        elif action == "cancel":
            if booking.state != "booked" or now >= booking.starts_at:
                raise conflict("booking_not_cancellable")
            booking.state = "cancelled_by_shop" if staff else "cancelled_by_customer"
            entitlement = booking.net_minor
        elif action == "reschedule":
            if booking.state != "booked" or now >= booking.starts_at:
                raise conflict("booking_not_movable")
            if not staff and now > booking.starts_at - timedelta(hours=24):
                raise conflict("staff_reschedule_required")
            if data.starts_at is None:
                raise HTTPException(422, detail={"code": "booking_start_required"})
            duration = booking.ends_at - booking.starts_at
            booking.starts_at = data.starts_at
            booking.ends_at = data.starts_at + duration
            booking.day = day_key(booking.store_id, data.starts_at)[1]
            with db.no_autoflush:
                if not fits(db, days, [booking], now, exclude={booking.id}):
                    raise conflict("workshop_unavailable")
            if slot is not None and slot.starts_at < booking.ends_at:
                raise conflict("workshop_finishes_after_pickup")
        elif action == "check-in":
            if booking.state != "booked":
                raise conflict("booking_not_confirmed")
            booking.state = "checked_in"
            booking.checked_in_at = now
        elif action == "complete":
            if booking.state != "checked_in":
                raise conflict("booking_not_checked_in")
            fitted = set(data.fitted_unit_ids)
            if not fitted.issubset({unit.id for _, unit in links}):
                raise conflict("fitted_units_not_in_booking")
            if fitted and not fit_valid:
                raise conflict("workshop_fit_unavailable")
            for link, unit in links:
                link.fitted = unit.id in fitted
            booking.state = "completed"
            booking.completed_at = now

        elif action == "no-show":
            if not data.reason or not data.reason.strip():
                raise HTTPException(422, detail={"code": "booking_reason_required"})
            if (
                booking.state != "booked"
                or booking.checked_in_at is not None
                or now < booking.starts_at + timedelta(minutes=15)
            ):
                raise conflict("booking_no_show_unavailable")
            booking.state = "no_show"
            entitlement = booking.net_minor - no_show_fee(booking.net_minor)
        elif action == "correct":
            if not data.reason or not data.reason.strip():
                raise HTTPException(422, detail={"code": "booking_reason_required"})
            if booking.state != "no_show":
                raise conflict("booking_correction_unavailable")
            booking.state = "corrected"
            entitlement = booking.net_minor

        reserved = (
            db.scalar(
                select(func.sum(Refund.amount_minor)).where(
                    Refund.booking_id == booking.id
                )
            )
            or 0
        )
        refund_minor = max(0, entitlement - int(reserved))
        if refund_minor:
            reserve_refund(
                db,
                order,
                capture,
                f"booking:{booking.id}:{action}",
                [],
                service_amount=refund_minor,
                booking_id=booking.id,
            )
        if action != "accept-loose":
            booking.reason = data.reason.strip() if data.reason else None
        booking.revision += 1
        record(
            db,
            order,
            f"booking:{booking.id}:{action}:{booking.revision}",
            actor.id if actor else order.principal,
            now,
        )
        return booking_detail(db, booking, refund_minor)


@router.post("/bookings/{booking_id}/{action}", dependencies=mutation)
def customer_booking_action(
    booking_id: UUID,
    action: CustomerAction,
    data: BookingAction,
    request: Request,
    response: Response,
    db: Database,
) -> BookingDetail:
    return change_booking(booking_id, action, data, request, response, db, staff=False)


@router.post("/admin/bookings/{booking_id}/{action}", dependencies=mutation)
def staff_booking_action(
    booking_id: UUID,
    action: StaffAction,
    data: BookingAction,
    request: Request,
    response: Response,
    db: Database,
) -> BookingDetail:
    return change_booking(booking_id, action, data, request, response, db, staff=True)
