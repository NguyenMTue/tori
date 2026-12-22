import logging
import os
import signal
from threading import Event

from sqlalchemy.exc import SQLAlchemyError

from tori.db import database_engine
from tori.payments import payment_tick
from tori.stripe_adapter import StripeAdapter

log = logging.getLogger(__name__)


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    try:
        adapter = StripeAdapter(os.environ.get("STRIPE_SECRET_KEY", ""))
        engine = database_engine()
    except (KeyError, ValueError, SQLAlchemyError):
        log.error(
            "Configure DATABASE_URL and a Stripe test secret key, and unset STRIPE_LOG, "
            "before starting the worker"
        )
        return 1

    stop = Event()

    def request_stop(signum: int, frame: object) -> None:
        stop.set()

    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)
    log.info("Payment worker started (test mode)")
    try:
        while not stop.is_set():
            try:
                payment_tick(engine, adapter, refunds=adapter, limit=10)
            except Exception as error:  # noqa: BLE001 - keep serving other payments
                # The type only: a message can carry provider or customer data.
                log.error("Payment worker failed: %s; will retry", type(error).__name__)
            stop.wait(5)
    finally:
        engine.dispose()
        log.info("Payment worker stopped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
