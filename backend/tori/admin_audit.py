from typing import Literal
from uuid import UUID

from sqlalchemy.orm import Session

from tori.models import AdminAuditEvent

AuditAction = Literal[
    "product.edit",
    "stock.receive",
    "stock.adjust",
    "role.change",
    "delivery.coverage",
    "delivery.fee",
    "delivery.fee_remove",
    "discount.policy",
    "discount.code",
]


def audit_change(
    db: Session,
    actor_id: UUID,
    action: AuditAction,
    *,
    subject_id: UUID | int | None = None,
    store_id: int | None = None,
) -> None:
    db.add(
        AdminAuditEvent(
            actor_id=actor_id,
            action=action,
            subject_id=str(subject_id) if subject_id is not None else None,
            store_id=store_id,
        )
    )
