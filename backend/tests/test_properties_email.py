from datetime import UTC, datetime
from unittest.mock import Mock

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st

from tori import account_mail
from tori.account import Mailbox

deterministic = settings(derandomize=True, deadline=None, max_examples=200)
words = st.text("abcdefghijklmnopqrstuvwxyz0123456789", min_size=1, max_size=8)
locals_ = st.lists(words, min_size=1, max_size=4).map(".".join)
domains = st.sampled_from(
    ["gmail.com", "googlemail.com", "example.com", "tori.vn", "bücher.de"]
)
# Any text, short enough that lower-casing cannot pass the length limit.
unicode_addresses = st.tuples(
    st.text(min_size=1, max_size=30), st.text(min_size=1, max_size=30)
).map(lambda parts: f"{parts[0]}@{parts[1]}.com")


def cap_key(email: str) -> str:
    keys: list[str] = []

    def count(db: object, key: str, window: datetime) -> int:
        keys.append(key)
        return 1

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(account_mail, "count_attempt", count)
        patch.setattr(
            account_mail, "half_hour", lambda: datetime(2026, 1, 1, tzinfo=UTC)
        )
        assert account_mail.recipient_allowed(Mock(), email)
    return keys[0]


@deterministic
@given(unicode_addresses)
def test_normalising_twice_changes_nothing_and_keeps_the_cap_key(raw: str) -> None:
    try:
        email = Mailbox(email=raw).email
    except ValueError:
        return
    assert Mailbox(email=email).email == email
    assert cap_key(email) == cap_key(raw)


@deterministic
@given(st.integers(1, 242))
@example(121)
@example(122)
@example(242)
def test_an_accepted_address_stays_accepted(length: int) -> None:
    # U+0130 lower-cases to two characters, so a long one passes max_length raw.
    raw = "\u0130" * length + "@example.com"
    try:
        email = Mailbox(email=raw).email
    except ValueError:
        assert len(raw.lower()) > 254
        return
    assert len(email) <= 254
    assert Mailbox(email=email).email == email


@deterministic
@given(locals_, domains)
def test_address_and_cap_key_ignore_case_and_outer_spaces(
    local: str, domain: str
) -> None:
    email = f"{local}@{domain}"
    shouted = f"  {local.upper()}@{domain.upper()} "
    assert Mailbox(email=shouted).email == email
    assert cap_key(shouted) == cap_key(email)


@deterministic
@given(locals_, words, st.sampled_from(["gmail.com", "googlemail.com"]))
def test_gmail_dots_and_tags_fold_in_the_cap_key_only(
    local: str, tag: str, domain: str
) -> None:
    spelled = f"{local}+{tag}@{domain}"
    assert cap_key(spelled) == cap_key(local.replace(".", "") + "@gmail.com")
    # The stored and mailed address keeps its dots, tag and domain.
    assert Mailbox(email=spelled).email == spelled


@deterministic
@given(words, words, words)
def test_other_domains_fold_tags_but_not_dots(a: str, b: str, tag: str) -> None:
    assert cap_key(f"{a}.{b}+{tag}@example.com") == cap_key(f"{a}.{b}@example.com")
    assert cap_key(f"{a}.{b}@example.com") != cap_key(f"{a}{b}@example.com")
