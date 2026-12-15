from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from tori.db import Database
from tori.models import HardwareFitEvidence, Product, Variant

router = APIRouter()
Reference = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)
]
Interface = Literal["handlebar_clamp", "seatpost_clamp", "pedal_thread", "valve"]
Result = Literal["fits", "does_not_fit", "unknown"]


class Source(BaseModel):
    kind: Literal["measurement", "supplier_specification"]
    reference: Reference
    recorded_on: date


class Length(BaseModel):
    value: Annotated[Decimal, Field(gt=0, allow_inf_nan=False)]
    unit: Literal["mm", "cm", "in"]

    def mm(self) -> Decimal:
        return (
            self.value
            * {"mm": Decimal(1), "cm": Decimal(10), "in": Decimal("25.4")}[self.unit]
        )


class Clamp(BaseModel):
    kind: Literal["clamp"]
    diameter: Length
    minimum: Length
    maximum: Length


class Standard(BaseModel):
    kind: Literal["standard"]
    host_standard: Literal["9/16-20", "1/2-20", "presta", "schrader", "dunlop"]
    attachment_standard: Literal["9/16-20", "1/2-20", "presta", "schrader", "dunlop"]


class Evidence(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dimensions: Annotated[Clamp | Standard, Field(discriminator="kind")]
    host_source: Source
    attachment_source: Source
    # Evidence that covers clearance, adapters and other conditions of this exact pair.
    installation_source: Source | None = None
    curated_conflict: Reference | None = None


class Check(BaseModel):
    host_sku: Reference
    attachment_sku: Reference
    interface: Interface


class Decision(BaseModel):
    result: Result
    reason: str
    evidence_id: int | None = None
    sources: list[Source] = Field(default_factory=list)


def check_hardware(db: Session, check: Check) -> Decision:
    variants = {
        variant.sku: variant
        for variant in db.scalars(
            select(Variant)
            .join(Product, Product.id == Variant.product_id)
            .where(
                Variant.sku.in_([check.host_sku, check.attachment_sku]),
                Variant.archived.is_(False),
                Product.lifecycle == "active",
            )
        )
    }
    host = variants.get(check.host_sku)
    attachment = variants.get(check.attachment_sku)
    if host is None or attachment is None or host.id == attachment.id:
        return Decision(result="unknown", reason="distinct_active_variants_required")
    record = db.scalar(
        select(HardwareFitEvidence)
        .where(
            HardwareFitEvidence.host_variant_id == host.id,
            HardwareFitEvidence.attachment_variant_id == attachment.id,
            HardwareFitEvidence.host_revision == host.revision,
            HardwareFitEvidence.attachment_revision == attachment.revision,
            HardwareFitEvidence.interface == check.interface,
        )
        .order_by(HardwareFitEvidence.id.desc())
        .limit(1)
    )
    if record is None:
        return Decision(result="unknown", reason="no_evidence_for_current_revisions")
    if record.withdrawn_at is not None:
        return Decision(result="unknown", reason="evidence_withdrawn")
    try:
        evidence = Evidence.model_validate(record.evidence)
    except ValidationError:
        return Decision(result="unknown", reason="invalid_recorded_evidence")

    sources = [evidence.host_source, evidence.attachment_source]
    if evidence.installation_source:
        sources.append(evidence.installation_source)

    def decision(result: Result, reason: str) -> Decision:
        return Decision(
            result=result, reason=reason, evidence_id=record.id, sources=sources
        )

    dimensions = evidence.dimensions
    if isinstance(dimensions, Clamp) and check.interface in {
        "handlebar_clamp",
        "seatpost_clamp",
    }:
        low, high = dimensions.minimum.mm(), dimensions.maximum.mm()
        if low > high:
            return decision("unknown", "invalid_recorded_range")
        matches = low <= dimensions.diameter.mm() <= high
    elif isinstance(dimensions, Standard) and check.interface in {
        "pedal_thread",
        "valve",
    }:
        standards = (
            {"9/16-20", "1/2-20"}
            if check.interface == "pedal_thread"
            else {"presta", "schrader", "dunlop"}
        )
        if {dimensions.host_standard, dimensions.attachment_standard} - standards:
            return decision("unknown", "evidence_for_different_interface")
        matches = dimensions.host_standard == dimensions.attachment_standard
    else:
        return decision("unknown", "evidence_for_different_interface")
    if evidence.curated_conflict and evidence.installation_source:
        return decision("does_not_fit", evidence.curated_conflict)
    if not matches:
        return decision("does_not_fit", "interface_mismatch")
    if evidence.installation_source is None:
        return decision("unknown", "installation_clearance_unverified")
    return decision("fits", "interface_and_installation_verified")


@router.post("/fit/check")
def hardware_fit(check: Check, db: Database) -> Decision:
    return check_hardware(db, check)
