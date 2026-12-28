from datetime import UTC, datetime, timedelta
from unittest.mock import Mock
from uuid import UUID

import pytest
from fastapi import HTTPException
from hypothesis import given, settings
from hypothesis import strategies as st

from tori import account_security, auth
from tori.models import User

deterministic = settings(derandomize=True, deadline=None, max_examples=200)
moments = st.datetimes(
    datetime(2000, 1, 1), datetime(2100, 1, 1), timezones=st.just(UTC)
)


def frozen(now: datetime) -> type[datetime]:
    class Clock(datetime):
        @classmethod
        def now(cls, tz: object = None) -> "Clock":
            return cls.fromtimestamp(0, UTC).replace(
                year=now.year,
                month=now.month,
                day=now.day,
                hour=now.hour,
                minute=now.minute,
                second=now.second,
                microsecond=now.microsecond,
            )

    return Clock


@deterministic
@given(moments, st.integers(1, 20), st.integers(1, 40))
def test_account_limit_window_and_retry_after(
    now: datetime, limit: int, attempts: int
) -> None:
    windows: list[datetime] = []

    def count(db: object, key: str, window: datetime) -> int:
        windows.append(window)
        return attempts

    db = Mock()
    user = User(id=UUID(int=1))
    refused = None
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(account_security, "datetime", frozen(now))
        patch.setattr(auth, "datetime", frozen(now))
        patch.setattr(account_security, "count_attempt", count)
        try:
            account_security.limit_account(db, user, "export", limit)
        except HTTPException as error:
            refused = error
        shared = auth.half_hour()

    window = windows[0]
    assert window == shared
    assert window.minute in (0, 30) and window.second == window.microsecond == 0
    assert window <= now < window + timedelta(minutes=30)
    assert (refused is not None) == (attempts > limit)
    if refused is not None:
        assert refused.status_code == 429 and refused.headers is not None
        wait = int(refused.headers["Retry-After"])
        assert 1 <= wait <= 1800
        # Waiting that long reaches the next window, less than a second late.
        late = now + timedelta(seconds=wait) - (window + timedelta(minutes=30))
        assert timedelta() <= late < timedelta(seconds=1)
        db.commit.assert_called_once()
