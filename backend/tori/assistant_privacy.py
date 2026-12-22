import re
import unicodedata

# House number followed by the usual first words of Vietnamese street names. A plain
# "number + words" rule would also remove "54 Trek Domane" or "2 mũ bảo hiểm".
_street = (
    r"(?:nguyễn|nguyen|trần|tran|lê|le|phạm|pham|hoàng|hoang|huỳnh|huynh|phan|vũ|vu|võ|vo"
    r"|đặng|dang|bùi|bui|đỗ|do|hồ(?! chí minh)|ngô|ngo|dương|duong|lý|ly|đinh|dinh|tôn|ton"
    r"|trương|truong|hai bà|hai ba|bà triệu|điện biên|dien bien|cách mạng|cach mang"
    r"|quang trung|pasteur|xô viết|nam kỳ|kim mã|cầu giấy|tây sơn|thái hà|láng|lạc long)"
)
# Typed without capitals, only names that are not also ordinary words (võ, lý, do, phan).
_plain_street = r"(?:nguyễn|nguyen|trần|lê|phạm|pham|hoàng|hoang|huỳnh|huynh|bùi|điện biên|cách mạng|hai bà)"
_house = r"\b\d{1,4}[a-zđ]?(?:/\d{1,4}[a-zđ]?)*"
_district = r"(?:quận|quan|phường|phuong|huyện|xã|thành phố|tp|[qp]\.?\s*\d)"
_capital = "[A-ZÀÁÂÃÈÉÊÌÍÒÓÔÕÙÚÝĂĐĨŨƠƯẠ-Ỹ]"
_private = re.compile(
    "|".join(
        (
            # Email, also spelled out, and links, which can carry an order token.
            r"[^\s]*@[^\s]*|https?://\S+|\bwww\.\S+",
            (
                r"[\w.+-]+\s*[(\[]?\b(?:at|a còng)\b[)\]]?\s*"
                r"(?:gmail|yahoo|hotmail|outlook|icloud)\s*(?:(?:\.|dot|chấm)\s*\w+)+"
            ),
            # Order codes: the shop's UUID or its start, TR-1001, and a labelled code.
            r"\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b",
            r"\b(?=[a-f]*\d)(?=\d*[a-f])[0-9a-f]{8,}\b",
            r"\b(?:tr|dh|đh|order)[-#]\d{3,}[\w-]*",
            (
                r"\b(?:mã(?: số)? đơn(?: hàng)?|ma don(?: hang)?|đơn(?: hàng)? (?:số|mã)"
                r"|order (?:id|code|number|no\.?))\s*(?:là|is)?\s*[:#]?\s*(?=[\w-]*\d)[\w-]{4,}"
            ),
            r"\border\s*#\s*[\w-]+",
            # Phones: Vietnamese numbers never start with 00, so grouped prices are safe.
            r"(?<!\w)(?:\(?\+?84\)?|\(?0(?=[ ._()\-/,]*[1-9]))(?:[ ._()\-/,]*\d){8,10}(?!\d)",
            (
                r"\b(?:(?:không|một|hai|ba|bốn|tư|năm|sáu|bảy|tám|chín)[\s,.-]+){7,}"
                r"(?:không|một|hai|ba|bốn|tư|năm|sáu|bảy|tám|chín)\b"
            ),
            # Cards, identity, passport and account numbers. Round amounts are kept.
            r"\b\d{4}(?:[ .-]\d{4}){3}\b|\b0\d{3}(?:[ .-]\d{4}){2}\b",
            r"\b\d{12,}\b|\b0\d{7,}\b|\b[a-z]\d{7,8}\b",
            r"\b(?!\d*000\b)\d{8,}\b(?!\s*(?:đ|₫|vnd|vnđ|đồng))",
            r"(?<![\d.,])\d{3}([ .-])\d{3}\1(?!000\b)\d{3,4}\b(?![.,]?\d|\s*(?:đ|₫|vnd|vnđ|đồng))",
            # Addresses.
            (
                rf"\b(?:số nhà|so nha|hẻm|ngõ|ngách|kiệt)\s*{_house[2:]}(?:\s+(?:đường|phố)\b)?"
                rf"(?-i:(?:\s+{_capital}\w*)*)"
            ),
            (
                rf"{_house}\s+(?:(?:đường|phố|street)\s+)?(?-i:(?={_capital})){_street}"
                rf"(?-i:(?:\s+{_capital}\w*)+)"
            ),
            rf"{_house}\s+(?:(?:đường|phố)\s+)?{_plain_street}(?:\s+\w+){{1,3}}?(?=\s*,?\s*{_district}\b)",
            rf"\b\d{{1,4}}(?:[a-zđ]|/\d[\da-zđ/]*)\s+{_street}\s+\w+",
            rf"{_house}\s+(?:nguyễn|trần|lê|huỳnh)\s+\w+",
            rf"\bsố\s+{_house[2:]}\s+(?:đường|phố)\s+(?!trường|đua|phố|sỏi|dài|đèo|núi)\w+",
            rf"{_house}\s+(?:đường|phố)(?-i:(?:\s+{_capital}\w*)+)",
            (
                r"\b\d{1,5}[a-z]?\s+(?!inch|speed|mm|cm|kg|km|million)(?:[a-z']+\s+){1,2}"
                r"(?:street|avenue|lane|boulevard)\b(?!\s+(?:bikes?|bicycles?|tyres?|tires?))"
            ),
            (
                r"\b(?:(?:địa chỉ|dia chi)(?:\s+(?:của|cua|tôi|toi|mình|minh|em|nhà|nha|giao|nhận|hàng))+"
                r"\s*(?:là|la|ở|o|:)|(?:my|home|shipping|delivery) address(?:\s+is|:))"
                r"(?!\s*(?:đâu|dau|gì|gi)\b)[^\n;!?]+"
            ),
            r"\b(?:địa chỉ|dia chi|address)\s*(?:là|is|:)?\s*(?=\d)[^\n;!?]+",
            # A name is removed only where it is announced; a bare name may pass.
            (
                r"\b(?:tên (?:tôi|mình|em|anh|chị) là|(?:tôi|mình|em|anh|chị) tên(?: là)?"
                rf"|my name is)\s+(?!gì\b|không\b|là gì)(?-i:{_capital}\w*(?:\s+{_capital}\w*){{0,4}}|\w+)"
            ),
        )
    ),
    re.IGNORECASE,
)

_figure = r"\d{1,4}(?:[.,]\d{1,2})?"
_million = r"(?:triệu|trieu|tr|củ(?!\s*(?:sạc|đề)))"
_currency = r"(?:\s*(?:đồng|vnđ|vnd|đ|₫)(?!\w))?"
_range = re.compile(
    rf"(?<![\w.,])({_figure})\s*(?:-|–|—|đến|den|tới|toi|to)\s*({_figure})\s*{_million}\b{_currency}",
    re.IGNORECASE,
)
_millions = re.compile(
    rf"(?<![\w.,])({_figure})\s*(?:{_million}(?:(\d{{1,3}})\b|\s*(rưỡi|ruoi)\b)"
    rf"|triệu\s+(\d)(?=\s*(?:$|[,.;?!]|đổ|trở|thôi|đồng|vnd))|(?:tr|trieu|củ(?!\s*(?:sạc|đề)))\b)"
    rf"{_currency}",
    re.IGNORECASE,
)
_plain = re.compile(
    rf"(?<![\w.,-])(\d{{3,8}}000)\b(?!\s*(?:km|m|mah|wh|w|lumens?|lux|g|gram|vòng|bước)\b){_currency}",
    re.IGNORECASE,
)
_metres = re.compile(r"(?<![\w.,])([12])m\s?(\d{1,2})(?!\w|[.,]\d)", re.IGNORECASE)


def _vnd(amount: float) -> str:
    return f"{round(amount):,}".replace(",", ".") + " VND"


def _number(value: str) -> float:
    return float(value.replace(",", ".")) * 1_000_000


def _single(match: re.Match[str]) -> str:
    whole, joined, half, spaced = match.groups()
    part = joined or spaced
    return _vnd(
        _number(whole) + (500_000 if half else float(f"0.{part or 0}") * 1_000_000)
    )


def clear_amounts(message: str) -> str:
    """Write shop shorthand (15tr, 1tr5, 10-15 triệu, 15000000) as full VND amounts."""
    message = _range.sub(
        lambda found: f"{_vnd(_number(found[1]))} - {_vnd(_number(found[2]))}", message
    )
    message = _millions.sub(_single, message)
    return _plain.sub(lambda found: _vnd(int(found[1])), message)


def model_text(message: str) -> str:
    """Remove private data by pattern and write shop shorthand as clear values."""
    message = "".join(
        char
        for char in unicodedata.normalize("NFKC", message)
        if char.isspace() or unicodedata.category(char) not in {"Cc", "Cf"}
    )
    message = clear_amounts(_private.sub("[private]", message))
    return _metres.sub(
        lambda found: f"{int(found[1]) * 100 + int(found[2].ljust(2, '0'))} cm", message
    ).strip()
