import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from threading import Lock
from typing import Annotated, Protocol
from urllib.request import urlopen

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

router = APIRouter()


@dataclass(frozen=True)
class Rate:
    vnd_per_usd: Decimal
    effective_date: date
    source: str


class RateProvider(Protocol):
    def fetch(self) -> Rate: ...


class ExchangeRateApi:
    url = "https://open.er-api.com/v6/latest/USD"

    def fetch(self) -> Rate:
        with urlopen(self.url, timeout=5) as response:
            payload = json.loads(response.read(65_536), parse_float=Decimal)
        if payload["result"] != "success" or payload["base_code"] != "USD":
            raise ValueError("Invalid exchange-rate response")
        value = payload["rates"]["VND"]
        timestamp = payload["time_last_update_unix"]
        if type(value) not in (int, Decimal) or type(timestamp) is not int:
            raise ValueError("Invalid VND rate or effective date")
        rate = Decimal(value)
        if not rate.is_finite() or rate <= 0:
            raise ValueError("Invalid VND rate")
        return Rate(
            rate,
            datetime.fromtimestamp(timestamp, UTC).date(),
            "ExchangeRate-API",
        )


class RateView(BaseModel):
    vnd_per_usd: Decimal
    effective_date: date
    fetched_at: datetime
    source: str
    stale: bool


def utc_now() -> datetime:
    return datetime.now(UTC)


class DailyRates:
    def __init__(
        self, provider: RateProvider, now: Callable[[], datetime] = utc_now
    ) -> None:
        self.provider = provider
        self.now = now
        self.lock = Lock()
        self.attempted_on: date | None = None
        self.latest: RateView | None = None

    def get(self) -> RateView | None:
        with self.lock:
            today = self.now().date()
            if self.attempted_on == today:
                return self.latest
            self.attempted_on = today
            try:
                rate = self.provider.fetch()
                if not rate.vnd_per_usd.is_finite() or rate.vnd_per_usd <= 0:
                    raise ValueError("Invalid rate")
                if rate.effective_date > today or (
                    self.latest and rate.effective_date < self.latest.effective_date
                ):
                    raise ValueError("Invalid effective date")
            except (OSError, ValueError, KeyError, TypeError, OverflowError):
                if self.latest is not None:
                    self.latest = self.latest.model_copy(update={"stale": True})
                return self.latest
            self.latest = RateView(
                vnd_per_usd=rate.vnd_per_usd,
                effective_date=rate.effective_date,
                fetched_at=self.now(),
                source=rate.source,
                stale=False,
            )
            return self.latest


daily_rates = DailyRates(ExchangeRateApi())


def rates() -> DailyRates:
    return daily_rates


@router.get("/exchange-rate")
def exchange_rate(cache: Annotated[DailyRates, Depends(rates)]) -> RateView:
    rate = cache.get()
    if rate is None:
        raise HTTPException(503, "USD rate is unavailable")
    return rate
