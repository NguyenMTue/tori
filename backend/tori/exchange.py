import json
from datetime import UTC, datetime
from decimal import Decimal
from urllib.request import urlopen

from tori.rates import RateObservation, RateProvider


class ExchangeRateApi(RateProvider):
    url = "https://open.er-api.com/v6/latest/USD"

    def fetch(self) -> RateObservation:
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
        return RateObservation("ExchangeRate-API", effective_on, rate)
