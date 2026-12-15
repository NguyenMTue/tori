import json
from collections.abc import Callable
from datetime import UTC, date, datetime
from decimal import Decimal
from urllib.request import urlopen


class ExchangeRateApi[Observation]:
    url = "https://open.er-api.com/v6/latest/USD"

    def __init__(
        self, observation: Callable[[str, date, Decimal], Observation]
    ) -> None:
        self.observation = observation

    def fetch(self) -> Observation:
        with urlopen(self.url, timeout=5) as response:
            payload = json.loads(response.read(65_536), parse_float=Decimal)
        try:
            if payload["result"] != "success" or payload["base_code"] != "USD":
                raise ValueError("Invalid exchange-rate response")
            value = payload["rates"]["VND"]
            timestamp = payload["time_last_update_unix"]
            if type(value) not in (int, Decimal) or type(timestamp) is not int:
                raise ValueError("Invalid VND rate or effective date")
            rate = Decimal(value)
            if not rate.is_finite() or rate <= 0:
                raise ValueError("Invalid VND rate")
            effective_on = datetime.fromtimestamp(timestamp, UTC).date()
        except (KeyError, TypeError, OverflowError) as error:
            raise ValueError("Invalid exchange-rate response") from error
        return self.observation("ExchangeRate-API", effective_on, rate)
