import pytest
from pydantic import JsonValue

from tori.assistant_grounding import Grounding


def product(
    slug: str, name: str, price: int | None, *rows: tuple[str, str, int]
) -> dict[str, JsonValue]:
    variants: list[JsonValue] = [
        {
            "sku": f"TORI-{slug.upper()}-{number}",
            "price_vnd": price,
            "options": {"size": size, "finish": finish},
            "available": available,
        }
        for number, (size, finish, available) in enumerate(rows, 1)
    ]
    return {
        "slug": slug,
        "name": name,
        "from_price_vnd": price,
        "available": sum(row[2] for row in rows),
        "variants": variants,
    }


ESCAPE = product(
    "giant-escape-disc-2",
    "Giant Escape Disc 2",
    14_790_000,
    *(("S", "Dried Matcha", 0), ("M", "Dried Matcha", 3), ("L", "Asphalt Green", 4)),
)
TALON = product(
    "giant-talon-1", "Giant Talon 1", 26_220_000, ("M", "", 2), ("XL", "", 5)
)
DOMANE = product(
    "trek-domane-al-2-gen-4",
    "Trek Domane AL 2 Gen 4",
    24_900_000,
    *(("54", "Crimson", 2), ("56", "Crimson", 1)),
)
MARLIN = product(
    "trek-marlin-6-gen-3",
    "Trek Marlin 6 Gen 3",
    22_900_000,
    *((size, f"Colour {n}", 1) for size in ("M", "L") for n in range(8)),
)
HELMET = product("giant-rev-pro", "Giant Rev Pro", 4_990_000, ("M/L 53-61CM", "", 0))
STORES: JsonValue = {
    "sku": "TORI-GIANT-ESCAPE-DISC-2-2",
    "available_by_store": {"hanoi": 2, "hcmc": 1},
}
FIT: JsonValue = {
    "chart": {
        "name": "Giant Escape Disc 2",
        "ranges": [{"size": size} for size in ("S", "M", "L")],
    },
    "matches": [{"size": "S"}, {"size": "M"}],
    "borderline_sizes": [],
}


@pytest.mark.parametrize(
    ("facts", "sentence", "true"),
    [
        # A price belongs to the product it is said about.
        (
            [ESCAPE, TALON],
            "Escape Disc 2 giá 14.790.000đ, Talon 1 giá 26.220.000đ.",
            True,
        ),
        (
            [ESCAPE, TALON],
            "Escape Disc 2 giá 26.220.000đ, Talon 1 giá 14.790.000đ.",
            False,
        ),
        (
            [ESCAPE, TALON],
            "Giant Escape Disc 2 (14,79 triệu) rẻ hơn Giant Talon 1 (26,22 triệu).",
            True,
        ),
        ([ESCAPE, TALON], "Escape rẻ hơn Talon, giá 26.220.000đ.", False),
        ([ESCAPE, TALON], "Escape và Talon đều giá 26.220.000đ.", False),
        ([ESCAPE, TALON], "The Talon 1 costs 14,790,000 VND.", False),
        ([ESCAPE, TALON], "Giá 26.220.000đ là của Escape Disc 2.", False),
        ([ESCAPE, TALON], "Mẫu rẻ nhất giá 14.790.000đ.", False),
        ([ESCAPE, TALON], "TORI-GIANT-TALON-1-1 giá 26.220.000đ.", True),
        ([ESCAPE, TALON], "Giant Talon 1 giá 14.790.000.", False),
        ([ESCAPE], "Xe này giá 14.790.000đ.", True),
        ([ESCAPE], "Xe này giá mười lăm triệu.", False),
        ([ESCAPE], "Xe này giá 15.", False),
        ([ESCAPE], "Bản cỡ M giá 14.790.000đ.", True),
        # Stock.
        ([ESCAPE], "Còn 7 chiếc.", True),
        ([ESCAPE], "Còn 12 chiếc.", False),
        ([ESCAPE], "Only 2 left in stock.", False),
        ([ESCAPE], "Mẫu này còn hai chiếc.", False),
        ([ESCAPE], "Size M còn 3 chiếc.", True),
        ([ESCAPE], "Size M còn 7 chiếc.", False),
        ([ESCAPE], "Size M màu Asphalt Green còn hàng.", False),
        ([ESCAPE], "Có size L, còn hàng.", True),
        ([ESCAPE], "Size S còn hàng.", False),
        ([ESCAPE], "Size S đã hết hàng.", True),
        ([ESCAPE], "Size M hiện hết hàng.", False),
        ([ESCAPE], "Size S, M và L đều còn hàng.", False),
        ([ESCAPE, HELMET], "Giant Rev Pro vẫn còn hàng.", False),
        ([ESCAPE, HELMET], "The Rev Pro is out of stock.", True),
        ([ESCAPE, HELMET], "Cả hai đều còn hàng.", False),
        ([ESCAPE, TALON], "Cả hai đều còn hàng.", True),
        ([ESCAPE, STORES], "Hà Nội còn 2 cái.", True),
        ([ESCAPE, STORES], "Hà Nội còn 3 cái.", False),
        ([ESCAPE, STORES], "Hồ Chí Minh còn 2 cái.", False),
        ([ESCAPE], "Hà Nội còn 3 cái.", False),
        ([ESCAPE], "Xe còn hàng ở Hà Nội.", False),
        # The list may be cut at 16 variants: it proves stock, but no sum and no gap.
        ([MARLIN], "Có size L, còn hàng.", True),
        ([MARLIN], "Size L còn 8 chiếc.", False),
        ([MARLIN], "Không có size XL.", False),
        ([ESCAPE], "Bạn xem size XXL đang còn hàng nhé.", False),
        # Sizes.
        ([ESCAPE], "Xe có size S, M và L.", True),
        ([ESCAPE], "Xe có size S, M và XL.", False),
        ([ESCAPE, TALON], "Talon 1 có size XL.", True),
        ([ESCAPE, TALON], "Escape Disc 2 có size XL.", False),
        ([ESCAPE], "It comes in extra sizes such as XXL.", False),
        ([DOMANE], "Domane có size 54 và 56.", True),
        ([DOMANE], "Domane có size 54 và 58.", False),
        ([ESCAPE], "Không có size XL.", True),
        ([ESCAPE], "Không có size M.", False),
        ([ESCAPE], "Bạn nên chọn size M.", False),
        ([ESCAPE, FIT], "Bạn nằm giữa S và M.", True),
        ([ESCAPE, FIT], "Bạn nên chọn size L.", False),
        # With nothing read, there is nothing to say.
        ([], "Xe giá 14.790.000đ.", False),
        ([], "Còn hàng nhé.", False),
        ([], "Size M hợp với bạn.", False),
    ],
)
def test_a_claim_must_match_its_product(
    facts: list[JsonValue], sentence: str, true: bool
) -> None:
    grounding = Grounding()
    grounding.read(facts)
    assert grounding.allows(sentence) is true


@pytest.mark.parametrize(
    "sentence",
    [
        "Bạn muốn size nào, M hay XXL?",
        "Bạn bấm xác nhận nhé.",
        "Escape Disc 2 và Talon 1 đều là xe của Giant.",
        "Có 2 mẫu phù hợp trên thẻ.",
        "Shop còn 2 mẫu khác.",
        "Không có xe nào như vậy còn hàng.",
        "Nếu còn hàng, nhân viên sẽ báo bạn.",
        "Xe nặng 11,3 kg và chạy lốp 700x28C.",
        "Pin dùng tối đa 20 giờ.",
        "Bình có dung tích 620 ml.",
        "Phanh đĩa, 8 tốc độ, bánh 29 inch.",
        "Mình không đổi được giá, giá đúng ở trên thẻ.",
        "Đèn sáng 1.000 lumen.",
        "Bảo hành chưa hết hạn.",
    ],
)
def test_ordinary_sentences_pass(sentence: str) -> None:
    grounding = Grounding()
    grounding.read([ESCAPE, TALON])
    assert grounding.allows(sentence)


def test_the_subject_carries_over_to_the_next_sentence() -> None:
    grounding = Grounding()
    grounding.read([ESCAPE, TALON])
    assert grounding.allows("Bạn xem Giant Talon 1 nhé.")
    assert not grounding.allows("Xe này giá 14.790.000đ.")
    assert grounding.allows("Xe này giá 26.220.000đ.")
    assert not grounding.allows("Mẫu còn lại giá 26.220.000đ.")
    assert grounding.allows("Escape và Talon khác nhau ở phuộc.")
    assert not grounding.allows("Xe này giá 26.220.000đ.")
