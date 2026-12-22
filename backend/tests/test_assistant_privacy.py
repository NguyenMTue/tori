import json
import unicodedata

import pytest

from tori.assistant_privacy import model_text
from tori.demo import catalogue_path

# The text the model must see. None: exactly what the visitor typed.
ORDINARY: dict[str, str | None] = {
    "xe đạp đi làm tầm 15tr": "xe đạp đi làm tầm 15.000.000 VND",
    "mũ bảo hiểm 1tr2 có không shop": "mũ bảo hiểm 1.200.000 VND có không shop",
    "tầm 1tr5 mua được gì": "tầm 1.500.000 VND mua được gì",
    "Tìm xe 10-15 triệu cho nữ": "Tìm xe 10.000.000 VND - 15.000.000 VND cho nữ",
    "ngân sách 15000000 thì mua xe nào": "ngân sách 15.000.000 VND thì mua xe nào",
    "cao 1m7 đi size nào": "cao 170 cm đi size nào",
    "Mình cao 1m65 nặng 60kg, chọn khung nào?": "Mình cao 165 cm nặng 60kg, chọn khung nào?",
    "2 triệu rưỡi mua được khóa nào": "2.500.000 VND mua được khóa nào",
    "tam 20 trieu co xe dua ko": "tam 20.000.000 VND co xe dua ko",
    "15 củ đổ lại có xe gấp không": "15.000.000 VND đổ lại có xe gấp không",
    "Phanh kêu cót két khi trời mưa": None,
    "lốp 700c x 28 còn hàng không?": None,
    "Có xe nào dưới 15 triệu không?": None,
    "Xe này 14.790.000đ có giảm giá không?": None,
    "xe size 54 đường trường còn không": None,
    "So sánh Trek Domane AL 2 Gen 4 với Giant Defy Advanced 2": None,
    "size 54 Trek Domane còn ở Hà Nội không?": None,
    "đơn 500k có được miễn phí giao hàng không?": None,
    "Đơn hàng của mình tới đâu rồi?": None,
    "Địa chỉ nhận hàng ở đâu, có gần quận 1 không?": None,
    "Shop có 2 mũ bảo hiểm cho trẻ 5 tuổi không?": None,
    "Pin xe điện đi được 80-100 km mỗi lần sạc à?": None,
    "đèn 1000 lumen, pin 10000 mAh giá sao": None,
    "Xích 12 tốc độ có vừa líp 11 tốc độ không?": None,
    "Muốn đổi yên vì đau lưng sau 3 tiếng đạp": None,
    "đi phượt Đà Lạt với vợ thì thuê hay mua": None,
    "What's the difference between city and gravel bikes?": None,
    "Is a 28 inch street bike OK for a 6'1\" rider?": None,
    "Can I pick it up on 24/12 at 10:30?": None,
    "I need the cheapest helmet, size M (57-61 cm), please": None,
}

PRIVATE = {
    "Gọi mình số 0912345678 nhé": "0912345678",
    "SĐT 091 234 5678": "091 234 5678",
    "sđt: 0912.345.678 gọi buổi tối": "0912.345.678",
    "call +84 912 345 678": "912 345 678",
    "số bàn (028) 3822 1234": "3822 1234",
    "không chín một hai ba bốn năm sáu bảy tám": "chín một hai",
    "Zalo 0912\u200b345\u200b678": "678",
    "gửi vào ngoc.nguyen@example.test": "ngoc",
    "mail ngoc.nguyen at gmail dot com": "nguyen",
    "kiểm tra 9b046c47-d238-456c-b8bc-bb92fbadd425": "9b046c47",
    "đơn TR-1001 của tôi đâu": "1001",
    "mã đơn hàng: AB12CD34": "AB12CD34",
    "order #558120 status": "558120",
    "giao tới 56B Nguyễn Du": "Nguyễn Du",
    "nhà ở 12/5 lê lợi, quận 1": "lê lợi",
    "hẻm 45/3 đường Cách Mạng Tháng Tám": "Cách Mạng",
    "ship to 12 Baker Street": "Baker",
    "Địa chỉ của mình là chung cư Sao Mai, tầng 8, Thủ Đức": "Sao Mai",
    "CCCD 079123456789": "079123456789",
    "thẻ 4111 1111 1111 1111 trả góp": "1111",
}


def test_ordinary_questions_keep_every_word_and_amount() -> None:
    assert len(ORDINARY) == 30
    assert {question: model_text(question) for question in ORDINARY} == {
        question: expected or question for question, expected in ORDINARY.items()
    }


def test_private_samples_are_removed() -> None:
    assert len(PRIVATE) == 20
    for message, secret in PRIVATE.items():
        filtered = model_text(message)
        assert secret not in filtered and "[private]" in filtered, message


@pytest.mark.parametrize("message", [*ORDINARY, *PRIVATE])
def test_filtering_stored_text_again_changes_nothing(message: str) -> None:
    once = model_text(message)
    assert model_text(once) == once


@pytest.mark.parametrize(
    "message",
    [
        "xe bánh 24 do Giant sản xuất",
        "mua 3 võ xe ở quận 7",
        "cho 2 lý do nên mua",
        "địa chỉ nhận xe ở đâu, 2 cửa hàng giống nhau không?",
        "2 củ sạc cho xe điện",
        "1 triệu 2 cái được không",
        "giá 15.000.000 - 20.000.000 thì có gì",
        "đèn dưới 1.200.000 đồng, sạc 0-100 trong 3 giờ",
    ],
)
def test_near_misses_pass(message: str) -> None:
    assert model_text(message) == message


def test_announced_name_goes_but_the_request_stays() -> None:
    assert (
        model_text("tên mình là Nguyễn Ngọc Xuyến, cần xe dưới 15tr")
        == "[private], cần xe dưới 15.000.000 VND"
    )
    assert model_text("mình tên ngọc cần mua mũ") == "[private] cần mua mũ"


def test_catalogue_text_and_skus_pass() -> None:
    for item in json.loads(catalogue_path.read_text()):
        for text in (
            f"{item['brand']} {item['name']}",
            f"Còn TORI-{item['id'].upper()}-3 không?",
            *item["description"].values(),
        ):
            plain = unicodedata.normalize("NFKC", text).strip()
            assert model_text(text) == plain
