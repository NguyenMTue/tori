from datetime import date
from decimal import Decimal
from io import BytesIO
from typing import NamedTuple

import pytest

from tori import exchange
from tori.exchange import ExchangeRateApi


class Observation(NamedTuple):
    source: str
    effective_on: date
    vnd_per_usd: Decimal


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        ('{"VND": 25781.125}', Decimal("25781.125")),
        ('{"VND": -1}', None),
        ('{"VND": NaN}', None),
        ('{"VND": true}', None),
        ("{}", None),
        ("null", None),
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
            ExchangeRateApi(Observation).fetch()
    else:
        assert ExchangeRateApi(Observation).fetch() == Observation(
            "ExchangeRate-API", date(2026, 12, 15), expected
        )


def test_provider_exposes_network_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    def offline(url: str, timeout: int) -> BytesIO:
        raise OSError("offline")

    monkeypatch.setattr(exchange, "urlopen", offline)
    with pytest.raises(OSError, match="offline"):
        ExchangeRateApi(Observation).fetch()
