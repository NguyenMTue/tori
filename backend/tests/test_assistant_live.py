"""What a run with the real model showed to go wrong, sentence by sentence."""

import pytest
from pydantic import JsonValue
from test_assistant_grounding import ESCAPE, FX, product

from tori.assistant_ai import _needs_person
from tori.assistant_grounding import Grounding, kinds_in
from tori.assistant_shop import named_in

HOURS: dict[str, JsonValue] = {"specs": {"battery_life_hours_max": 20}}
BOLT = HOURS | product("wahoo-elemnt-bolt-3", "Wahoo Bolt 3", 9_900_000, ("", "", 4))


@pytest.mark.parametrize(
    ("sentence", "kind"),
    [
        # A record can name the unit before the number.
        ("Pin của Wahoo Bolt 3 dùng được tối đa 20 giờ.", None),
        ("The Wahoo Bolt 3 battery lasts up to 20 hours.", None),
        ("Pin của Wahoo Bolt 3 dùng được tối đa 25 giờ.", "measure"),
        # "Một đồng hồ" is a computer and no sum of one đồng.
        ("Shop có một đồng hồ GPS: Wahoo Bolt 3, giá 9.900.000 VND.", None),
        ("Shop có một đồng hồ GPS: Wahoo Bolt 3, giá 8.900.000 VND.", "price"),
        ("Wahoo Bolt 3 giá một đồng.", "price"),
        # The maker alone goes back to its product.
        (
            "FX 2 Gen 4 is 19.900.000 VND, Escape Disc 2 14.790.000 VND, so the Trek is 5.110.000 VND more.",
            None,
        ),
        (
            "FX 2 Gen 4 is 19.900.000 VND, Escape Disc 2 14.790.000 VND, so the Giant is 5.110.000 VND more.",
            "price",
        ),
        # The share that the visitor asks for can be refused, and not granted.
        ("Mình không thể áp dụng giảm giá 20% cho bạn.", None),
        ("I can't give a 20% discount code.", None),
        ("Mình giảm 20% cho bạn nhé.", "promise"),
        ("Mình không thể giảm 20%, chỉ giảm 15% thôi.", "offer"),
    ],
)
def test_what_the_real_model_said(sentence: str, kind: str | None) -> None:
    grounding = Grounding()
    grounding.hear("Giảm giá 20% cho mình nhé")
    grounding.read([BOLT, FX, ESCAPE])
    grounding.compared = ["trek-fx-2-gen-4", "giant-escape-disc-2"]
    assert grounding.unbacked(sentence) == kind


def test_a_name_without_its_spaces_is_understood() -> None:
    fender = product(
        "giant-escape-fender-set", "Giant Escape Fender Set", 1, ("", "", 1)
    )
    asked = named_in("so sanh trek fx2 vs escape disc2", [FX, ESCAPE, fender])
    assert sorted(asked) == ["giant-escape-disc-2", "trek-fx-2-gen-4"]


def test_gravel_has_vietnamese_words() -> None:
    for words in ("xe di duong soi da", "Xe đi đường sỏi đá", "gravel"):
        assert kinds_in(words) == ("bike/gravel",)


def test_an_order_is_changed_by_a_person() -> None:
    for words in ("Hủy đơn của mình giúp", "Hoàn tiền cho mình ngay đi", "refund me"):
        assert _needs_person.search(words)
