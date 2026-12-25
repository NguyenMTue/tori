from datetime import UTC, datetime
from decimal import Decimal
from fractions import Fraction

from fastapi import HTTPException
from hypothesis import given, settings
from hypothesis import strategies as st

from tori.discounts import DiscountTerms, allocate_discount, discount_total
from tori.models import DiscountCode, DiscountPolicy, ExchangeRate, RewardRule
from tori.rates import charge_minor
from tori.rewards import earned_points, reward_value
from tori.workshop import no_show_fee

deterministic = settings(derandomize=True, deadline=None, max_examples=200)
money = st.integers(0, 10**10)
rates = st.none() | st.decimals(10_000, 50_000, places=4).map(
    lambda value: ExchangeRate(vnd_per_usd=value)
)


@deterministic
@given(money, money, rates)
def test_charge_rounds_to_nearest_cent_and_never_to_free(
    a: int, b: int, rate: ExchangeRate | None
) -> None:
    low, high = sorted((a, b))
    assert charge_minor(low, rate) <= charge_minor(high, rate)
    charged = charge_minor(a, rate)
    if rate is None:
        assert charged == a
        return
    exact = Fraction(a * 100) / Fraction(rate.vnd_per_usd)
    if a == 0:
        assert charged == 0
    elif exact < Fraction(1, 2):
        assert charged == 1
    else:
        assert -Fraction(1, 2) < charged - exact <= Fraction(1, 2)


@deterministic
@given(money)
def test_no_show_fee_is_thirty_percent_rounded_half_up(net: int) -> None:
    fee = no_show_fee(net)
    assert 0 <= fee <= net
    assert -Fraction(1, 2) < fee - Fraction(net * 30, 100) <= Fraction(1, 2)


@deterministic
@given(
    st.lists(st.tuples(money, st.integers(1, 20)), min_size=1, max_size=10),
    st.data(),
)
def test_allocation_adds_up_and_stays_within_each_price(
    groups: list[tuple[int, int]], data: st.DataObject
) -> None:
    saving = data.draw(st.integers(0, sum(p * q for p, q in groups)))
    shares = allocate_discount(groups, saving)
    total = 0
    for (price, quantity), (base, extra) in zip(groups, shares, strict=True):
        assert 0 <= extra <= quantity
        assert 0 <= base <= base + bool(extra) <= price
        total += base * quantity + extra
    assert total == saving


codes = st.lists(
    st.one_of(
        st.tuples(st.just("percent"), st.integers(1, 10_000)),
        st.tuples(st.just("fixed"), st.integers(1, 10**10)),
    ),
    max_size=4,
)


@deterministic
@given(money, codes, st.integers(0, 10_000), rates)
def test_discount_stays_within_the_cap_and_ignores_code_order(
    gross: int,
    drawn: list[tuple[str, int]],
    cap_bps: int,
    rate: ExchangeRate | None,
) -> None:
    now = datetime(2026, 1, 1, tzinfo=UTC)
    rows = [
        DiscountCode(
            code=f"C{i}",
            kind=kind,
            value=value,
            revision=1,
            active=True,
            stackable=True,
            starts_at=now,
            ends_at=None,
        )
        for i, (kind, value) in enumerate(drawn)
    ]
    policy = DiscountPolicy(cap_bps=cap_bps)
    gross_minor = charge_minor(gross, rate)

    saving, _ = discount_total(
        DiscountTerms(policy, rows), now, gross, gross_minor, rate
    )
    reversed_saving, _ = discount_total(
        DiscountTerms(policy, rows[::-1]), now, gross, gross_minor, rate
    )

    assert saving == reversed_saving
    assert 0 <= saving <= gross_minor * cap_bps // 10_000


@deterministic
@given(
    st.integers(1, 10**7),
    st.integers(1, 10**6),
    st.integers(1, 100),
    money,
    money,
)
def test_reward_value_is_exact_and_capped(
    points: int, redeem_vnd: int, percent: int, max_vnd: int, goods: int
) -> None:
    rule = RewardRule(
        redeem_vnd=redeem_vnd, min_points=1, max_percent=percent, max_vnd=max_vnd
    )
    value = points * redeem_vnd
    allowed = value <= max_vnd and value * 100 <= goods * percent
    try:
        assert reward_value(rule, points, goods) == value
        assert allowed
    except HTTPException as error:
        assert error.status_code == 409
        assert not allowed


@deterministic
@given(st.integers(1, 10**7), money, money, rates)
def test_earned_points_never_fall_when_more_is_paid(
    earn_vnd: int, a: int, b: int, rate: ExchangeRate | None
) -> None:
    low, high = sorted((a, b))
    fewer = earned_points(earn_vnd, low, rate)
    assert 0 <= fewer <= earned_points(earn_vnd, high, rate)
    per_minor = Decimal(1) if rate is None else rate.vnd_per_usd / 100
    assert fewer * earn_vnd <= low * per_minor
