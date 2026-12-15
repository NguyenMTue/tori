from datetime import UTC, date, datetime
from decimal import Decimal
from io import BytesIO

import pytest
from fastapi.testclient import TestClient

from tori import exchange
from tori.exchange import DailyRates, ExchangeRateApi, Rate, rates
from tori.main import app


class Provider:
    def __init__(self) -> None:
        self.calls = 0
        self.rate: Rate | None = None

    def fetch(self) -> Rate:
        self.calls += 1
        if self.rate is None:
            raise OSError("offline")
        return self.rate


def test_daily_cache_and_last_known_rate(monkeypatch: pytest.MonkeyPatch) -> None:
    today = datetime(2026, 12, 15, 23, 59, tzinfo=UTC)
    provider = Provider()
    cache = DailyRates(provider, lambda: today)
    monkeypatch.setitem(app.dependency_overrides, rates, lambda: cache)
    client = TestClient(app)
    assert client.get("/api/exchange-rate").status_code == 503
    assert client.get("/api/exchange-rate").status_code == 503
    assert provider.calls == 1

    today = datetime(2026, 12, 16, tzinfo=UTC)
    provider.rate = Rate(Decimal("25781.25"), date(2026, 12, 15), "fake")
    good = client.get("/api/exchange-rate").json()
    assert good == {
        "vnd_per_usd": "25781.25",
        "effective_date": "2026-12-15",
        "fetched_at": "2026-12-16T00:00:00Z",
        "source": "fake",
        "stale": False,
    }
    provider.rate = None
    assert client.get("/api/exchange-rate").json() == good
    assert provider.calls == 2

    today = datetime(2026, 12, 17, tzinfo=UTC)
    assert client.get("/api/exchange-rate").json() == {**good, "stale": True}
    assert client.get("/api/exchange-rate").json() == {**good, "stale": True}
    assert provider.calls == 3

    today = datetime(2026, 12, 18, tzinfo=UTC)
    provider.rate = Rate(Decimal(25900), date(2026, 12, 18), "fake")
    recovered = client.get("/api/exchange-rate").json()
    assert recovered["vnd_per_usd"] == "25900"
    assert not recovered["stale"]
    assert provider.calls == 4


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        ('{"VND": 25781.125}', Decimal("25781.125")),
        ('{"VND": -1}', None),
        ('{"VND": NaN}', None),
        ('{"VND": true}', None),
    ],
)
def test_provider_parses_published_contract(
    monkeypatch: pytest.MonkeyPatch, data: str, expected: Decimal | None
) -> None:
    def fake_open(url: str, timeout: int) -> BytesIO:
        assert url == ExchangeRateApi.url
        assert timeout == 5
        return BytesIO(
            (
                '{"result":"success","base_code":"USD","time_last_update_unix":'
                f'1797292800,"rates":{data}}}'
            ).encode()
        )

    monkeypatch.setattr(exchange, "urlopen", fake_open)
    if expected is None:
        with pytest.raises(ValueError):
            ExchangeRateApi().fetch()
    else:
        assert ExchangeRateApi().fetch() == Rate(
            expected, date(2026, 12, 15), "ExchangeRate-API"
        )
