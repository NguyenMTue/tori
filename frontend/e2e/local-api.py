from uuid import UUID

from fastapi import Depends, HTTPException, Request

from tori.auth import require_origin
from tori.db import Database
from tori.fulfilment import owner_order
from tori.main import app
from tori.models import Payment
from tori.payments import SessionObservation, apply_observation


@app.post("/api/e2e/orders/{order_id}/capture", dependencies=[Depends(require_origin)])
def capture(order_id: UUID, request: Request, db: Database) -> dict[str, str]:
    with db.begin():
        order = owner_order(db, order_id, request)
        payment = db.get(Payment, order_id)
        if payment is None or payment.expected_minor <= 0:
            raise HTTPException(409, "Expected card payment")
        apply_observation(
            db,
            SessionObservation(
                session_id=f"e2e-session-{order_id}",
                order_id=order_id,
                checkout_id=order.checkout_id,
                attempt_id=order_id,
                currency=payment.currency,
                amount_minor=payment.expected_minor,
                status="paid",
                intent_id=f"e2e-intent-{order_id}",
            ),
        )
        return {"state": order.state}
