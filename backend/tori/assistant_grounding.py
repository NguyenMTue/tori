"""Check what an answer says about price, stock and size against this turn's records.

The product cards carry the real data, so the check is strict: a statement that cannot be
tied to one product and to its record is replaced, also when it happens to be true.
shortcut: one unknown word that opens a sentence is seen as a product only right before
"giá" or "costs", add a brand list if the live run shows other forms.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from itertools import pairwise, product
from typing import Literal

from pydantic import JsonValue

from tori.assistant_privacy import clear_amounts

# What an unbacked sentence was about. The turn record keeps this and never the text.
Kind = Literal[
    "price", "stock", "size", "offer", "warranty", "product", "length", "contact"
]

_number = r"\d+(?:[.,]\d+|[\u00a0\u202f ]\d{3}(?!\d))*"
_currencies = r"triệu|million|nghìn|ngàn|thousand|củ|tr\b|k\b|₫|đ\b|đồng|vnd\b|usd\b|dollars?\b|\$|€|£"
_amount = re.compile(
    rf"(?P<before>vnd\b|usd\b|₫|\$|€|£)\s*(?P<prefixed>{_number})|(?P<number>{_number})\s*(?P<unit>{_currencies})"
    r"|(?P<bare>(?<![\w.,-])(?:\d{1,3}(?:[.,]\d{3})+|\d{6,})(?![\w-]|[.,]\d|\s*(?:mah|wh|km|m|g|lumens?|lux|vòng)\b))",
    re.IGNORECASE,
)
_spelled = (
    r"một|mốt|hai|ba|bốn|tư|năm|lăm|sáu|bảy|tám|chín|mười|mươi|trăm|rưỡi"
    r"|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|\w+teen"
    r"|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|half"
)
_ungrounded_amount = re.compile(
    r"\b(?:giá|price|costs?|priced|giảm|discount)\s*(?:là|is|at|of|:|còn|chỉ|only|khoảng|about|tầm)*\s*\d+"
    r"(?![\d.,]*\s*(?:xe|mẫu|chiếc|sản phẩm|loại|bikes?|models?|products?)\b)"
    rf"|\b(?:{_spelled})\s+(?:triệu|nghìn|ngàn|đồng|củ|million|thousand|dollars?|dong)\b",
    re.IGNORECASE,
)
_limit = re.compile(
    r"(?P<under>dưới|không quá|tối đa|đến|tới|(?:rẻ|thấp|ít|không) hơn|vnd\s*-|under|below|up to|within|less than|at most)"
    r"|(?P<over>trên|hơn|từ|over|above|more than|at least)"
    r"|(?P<budget>ngân sách|budget)",
    re.IGNORECASE,
)
_nothing_found = re.compile(
    r"\b(?:không có|chưa có|không còn|không tìm thấy|chưa tìm thấy|no(?! (?:problem|worries|doubt))|none|nothing"
    r"|don't have|do not have|(?:couldn't|could not|didn't|did not) find)\b",
    re.IGNORECASE,
)
_reduction = re.compile(
    r"\b(?:giảm|khuyến mãi|tặng|hoàn|discount|off|refund|voucher|sale)\b", re.IGNORECASE
)

# "Với 16 triệu, ..." opens with the visitor's money and goes on to something else.
_money_first = re.compile(
    r"\s*(?:(?:với|trong|tầm|khoảng|mức|with|for|around|about)\s+)+", re.IGNORECASE
)
_goes_on = re.compile(
    r"\s*(?:,|thì\b|bạn\b|mình\b|you\b)(?!\s*(?:giá|là|price)\b)\s*\w", re.IGNORECASE
)
_offer = re.compile(
    r"\b(?:khuyến mãi|khuyến mại|ưu đãi|giảm giá|đang giảm|giảm \d|sale|discount\w*|promotions?|promo|vouchers?)\b",
    re.IGNORECASE,
)
_percent = re.compile(r"\d\s*(?:%|phần trăm\b|percent\b)", re.IGNORECASE)
_measured = re.compile(
    r"\b(?:pin|sạc|battery|charg\w*|carbon|cotton|polyester|nylon|tái chế|recycled|dốc|grade|gradient)\b",
    re.IGNORECASE,
)
_not_offered = re.compile(
    r"\b(?:không(?! chỉ)|chưa|hỏi|liên hệ|no|not(?! only)|cannot|ask|contact)\b|n['’]t\b",
    re.IGNORECASE,
)
# No record of the shop holds a warranty, so a stated length has nothing behind it.
_warranty = re.compile(r"\b(?:bảo hành|warrant\w+|guarantee\w*)\b", re.IGNORECASE)
_length_of_time = re.compile(
    rf"\b(?:(?:\d+|{_spelled})[\s-]*(?:năm|tháng|years?|months?)|trọn đời|lifetime)\b",
    re.IGNORECASE,
)
_joined = re.compile(r"(?:\s|,|/|&|\b(?:và|với|hoặc|hay|cùng|and|or|with)\b)*")
_other = re.compile(r"\b(?:kia|còn lại|other)\b", re.IGNORECASE)
_compared = re.compile(r"\b(?:hơn|than)\b", re.IGNORECASE)
_letters = r"XXS|2XS|XS|XXL|2XL|XL|M/L|ML|S|M|L"
_size = re.compile(
    rf"(?<![\w/'’.-])(?<!\d )(?:(?-i:{_letters})|(?<=size )(?:{_letters})|(?<=cỡ )(?:{_letters}))(?![\w/'’-])"
    rf"|(?<![\w-])(?:small|medium|large)(?![\w-])",
    re.IGNORECASE,
)
_numbered_size = re.compile(
    r"\b(?:sizes?|cỡ|khung|frames?)\s*(?:là|is|are|:|số)?\s*"
    r"(?P<list>\d{2}(?:\.\d)?(?:\s*(?:/|-|và|hoặc|hay|đến|or|and|to)\s*\d{2}(?:\.\d)?)*)"
    r"(?![\w.,]*\d|\w|\s*(?:inch|cm|mm|[\"”x×]))",
    re.IGNORECASE,
)
_words = {"SMALL": "S", "MEDIUM": "M", "LARGE": "L"}
_list_comma = re.compile(rf"(?<=[\w\"])\s*,\s*(?=(?:{_letters}|\d{{2}})\b(?![.,]?\d))")
_clause = re.compile(r"[;:(]|,(?!\d)|\b(?:nhưng|but)\b", re.IGNORECASE)
_recommended = re.compile(
    r"\b(?:cao|tall|height|hợp|vừa|nên|gợi ý|thử|fits?|suits?|suggests?|try|recommend\w*|should)\b",
    re.IGNORECASE,
)
_condition = re.compile(
    r"\b(?:nếu|kiểm tra|if|whether)\b|\bcòn (?:hàng )?(?:không|ko|hay)\b",
    re.IGNORECASE,
)
_sold_out = re.compile(
    r"\b(?:hết(?! hạn)|không còn|chưa có hàng|không có hàng|không (?:có )?sẵn|out of stock|sold out|unavailable"
    r"|(?:not|isn't|aren't) (?:currently )?(?:available|in stock)|no longer|none left)\b",
    re.IGNORECASE,
)
_in_stock = re.compile(
    r"\b(?:còn hàng|còn đủ|còn (?:size|cỡ|màu)|có sẵn|sẵn hàng|có hàng|in stock|available)\b",
    re.IGNORECASE,
)
# "No electric bike ..." is about a group, not about the product of the page.
_none_of_a_group = re.compile(
    r"\b(?:không|chưa) (?:có|còn|tìm thấy)\b[^,.;:]*\bnào\b"
    r"|\b(?:no|any)\s+(?:[\w-]+\s+){0,3}(?:bikes?|helmets?|models?|products?|items?)\b",
    re.IGNORECASE,
)
_absent = re.compile(
    r"\b(?:không|chưa|hết|no|not|without|out of|sold out)\b|n't\b", re.IGNORECASE
)
_stores = {
    "hanoi": re.compile(r"\b(?:hà nội|ha noi|hanoi)\b", re.IGNORECASE),
    "hcmc": re.compile(
        r"\b(?:hồ chí minh|ho chi minh|hcmc?|sài gòn|sai gon|saigon)\b", re.IGNORECASE
    ),
}
_counts = dict(
    zip(
        ["một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín", "mười"],
        range(1, 11),
        strict=True,
    )
) | dict(
    zip(
        ["one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"],
        range(1, 11),
        strict=True,
    )
)
_piece = r"(?:chiếc|cái|đôi|bộ|sản phẩm|units?|pieces?|pairs?|left|in stock|available)"
_any_store = "|".join(words.pattern for words in _stores.values())
# In words only right after "còn" or "only": "một chiếc xe" is no count.
_count = re.compile(
    rf"(?<![\w.,/#-])(?<!kèm )(?<!with )(?P<value>\d{{1,4}})(?:\s*(?:xe|bikes?))?\s*{_piece}\b"
    rf"|\b(?:còn(?: lại)?|only|just)\s+(?:(?:mỗi|chỉ|đúng|có)\s+)*(?P<spelled>{'|'.join(_counts)})\s+(?:chiếc|cái|đôi|units?|pieces?|pairs?|left|in stock)\b"
    rf"|(?<![\w.,/#-])(?P<at>\d{{1,4}})\s+(?:ở|tại|in|at)\s+(?:(?:cửa hàng|kho|tp\.?)\s*)?(?:{_any_store})"
    r"|\b(?:còn(?: lại)?|tồn(?: kho)?|only|stock)\s*(?:là|is|:|có|đúng|khoảng|about|just)*\s*(?P<left>\d{1,4})"
    r"(?![\w%\"”]|[.,]\d|\s*(?:mẫu|màu|loại|cỡ|size|phiên|cửa|lựa|models?|colou?rs?|options?|stores?"
    r"|kg|g|mm|cm|km|giờ|phút|ngày|tiếng|năm|tháng|hours?|days?|years?|months?|psi|bar|tốc)\b)",
    re.IGNORECASE,
)
_stock_words = re.compile(
    r"\b(?:còn|tồn|kho|sẵn|stock|left|available)\b", re.IGNORECASE
)
# Words that many product names share: alone they do not name a product.
_generic = {
    "disc",
    "mips",
    "line",
    "road",
    "gloves",
    "jersey",
    "sleeve",
    "speed",
    "light",
    "race",
    "path",
    "short",
    "long",
    "control",
    "tower",
    "comfort",
    "electric",
    "tool",
    "chain",
    "pedals",
    "socks",
    "seat",
    "rear",
    "multi",
    "water",
    "bottle",
    "handlebar",
    "cage",
    "clamp",
    "installation",
    "tubeless",
    "tire",
    "lever",
    "saddle",
    "combo",
    "coil",
    "flex",
    "frame",
    "roller",
    "advance",
    "finger",
    "cadence",
    "sensor",
    "transmission",
    "system",
    "with",
    "mini",
    "ultra",
    "lite",
    "power",
}
_plain_words = set(
    "size cỡ màu giá mẫu xe bản tori ai vnd the this that shop bike frame khung theo trong"  # noqa: SIM905
    " việt nam vietnam stripe paypal vnpay momo zalo email".split()
)
_unknown_name = re.compile(
    r"(?<![\w.-])[A-Z][\w'’-]*(?:\s+(?:[A-Z][\w'’.-]*|\d[\w.-]*))+"
    r"|(?<=[\w,] )[A-Z][a-z]{3,}(?![\w-])"
    r"|(?<![\w.-])[A-Z][a-z]{3,}(?=\s+(?:giá|costs?)\b)"
)
# "Escape Disc 3" when the shop only has the Escape Disc 2.
_other_number = re.compile(
    r"\s+(\d{1,2})(?=\s+(?:giá|còn|hết|có|đang|costs?|is|has|are)\b|\s*(?:[:;!?(]|[.,](?!\d)|$))"
)


def _name_runs(name: str) -> Iterator[str]:
    """Every run of words of a product name that can stand for the product."""
    words = name.split()
    for start in range(len(words)):
        for end in range(start + 1, len(words) + 1):
            run = " ".join(words[start:end]).strip(' -"').casefold()
            if end - start == 1 and (
                run in _generic
                or run == words[0].casefold()
                or not re.match(r"[^\W\d]{4}", run)
            ):
                continue
            if re.search(r"[^\W\d]", run):
                yield run


def sizes_in(text: str) -> set[str]:
    found = {_words.get(size.upper(), size.upper()) for size in _size.findall(text)}
    for match in _numbered_size.finditer(text):
        found.update(re.findall(r"\d{2}(?:\.\d)?", match["list"]))
    return found


@dataclass(frozen=True)
class Item:
    sku: str
    sizes: frozenset[str]
    finish: str
    price: int | None
    available: int


@dataclass
class Record:
    name: str
    prices: set[int] = field(default_factory=set)
    available: int | None = None
    items: list[Item] = field(default_factory=list)
    told: str = ""

    @property
    def complete(self) -> bool:
        """Only 16 variants reach the model: a longer list proves no sum and no gap."""
        return len(self.items) < 16

    @property
    def sizes(self) -> set[str]:
        return {size for item in self.items for size in item.sizes}


@dataclass(frozen=True)
class Mention:
    start: int
    end: int
    slugs: frozenset[str]


def amount(match: re.Match[str]) -> Decimal | None:
    unit = (match["unit"] or match["before"] or "").lower()
    if unit in {"usd", "dollar", "dollars", "$", "€", "£"}:
        return None
    raw = match["number"] or match["prefixed"] or match["bare"]
    number = re.sub(r"\s", "", raw)
    scale = (
        1_000_000
        if unit in {"triệu", "tr", "million", "củ"}
        else 1_000
        if unit in {"nghìn", "ngàn", "thousand", "k"}
        else 1
    )
    try:
        if scale == 1:
            if not re.fullmatch(r"\d+|\d{1,3}([.,\s])\d{3}(?:\1\d{3})*", raw):
                return None
            return Decimal(number.replace(".", "").replace(",", ""))
        return Decimal(number.replace(",", ".")) * scale
    except InvalidOperation:
        return None


@dataclass
class Grounding:
    """The records read in this turn. Nothing from an earlier answer counts."""

    products: dict[str, Record] = field(default_factory=dict)
    catalogue: dict[str, str] = field(default_factory=dict)
    skus: dict[str, str] = field(default_factory=dict)
    stores: dict[tuple[str, str], int] = field(default_factory=dict)
    fitting: set[str] = field(default_factory=set)
    charted: set[str] = field(default_factory=set)
    budgets: set[Decimal] = field(default_factory=set)
    latest: list[str] = field(default_factory=list)
    focus: str | None = None

    def hear(self, said: str) -> None:
        for match in _amount.finditer(said):
            if (value := amount(match)) is not None:
                self.budgets.add(value)

    def read(self, facts: JsonValue) -> None:
        latest: list[str] = []
        for entry in facts if isinstance(facts, list) else [facts]:
            if isinstance(entry, dict):
                latest += self._read_entry(entry)
        if latest:
            self.latest = list(dict.fromkeys(latest))
            self.focus = self.latest[0] if len(self.latest) == 1 else None

    def _read_entry(self, entry: dict[str, JsonValue]) -> list[str]:
        match entry:
            case {"slug": str(slug), "name": str(name)}:
                record = self.products.setdefault(slug, Record(name))
                record.told += f" {entry}".casefold()
                price, available = entry.get("from_price_vnd"), entry.get("available")
                if isinstance(price, int):
                    record.prices.add(price)
                if isinstance(available, int):
                    record.available = available
                variants = entry.get("variants")
                if isinstance(variants, list):
                    record.items = [
                        self._item(slug, record, variant)
                        for variant in variants
                        if isinstance(variant, dict)
                    ]
                return [slug]
            case {"sku": str(sku), "available_by_store": dict(stores)}:
                for store, count in stores.items():
                    if isinstance(count, int):
                        self.stores[sku, store] = count
                return [self.skus[sku]] if sku in self.skus else []
            case {"sku": str(sku), "unit_vnd": int()}:
                return [self.skus[sku]] if sku in self.skus else []
            case {"chart": {"ranges": list(ranges)}, "matches": list(matches)}:
                for rows, known in ((ranges, self.charted), (matches, self.fitting)):
                    for row in rows:
                        if isinstance(row, dict):
                            known |= sizes_in(str(row.get("size")))
                for size in cast_list(entry.get("borderline_sizes")):
                    self.fitting |= sizes_in(str(size))
        return []

    def _item(self, slug: str, record: Record, variant: dict[str, JsonValue]) -> Item:
        sku, options = str(variant.get("sku")), variant.get("options")
        price, available = variant.get("price_vnd"), variant.get("available")
        options = options if isinstance(options, dict) else {}
        size = str(options.get("size") or "")
        self.skus[sku] = slug
        if isinstance(price, int):
            record.prices.add(price)
        return Item(
            sku,
            frozenset(
                sizes_in(size) | set(re.findall(r"^\d{2}(?:\.\d)?(?=\"?$)", size))
            ),
            str(options.get("finish") or "").casefold(),
            price if isinstance(price, int) else None,
            available if isinstance(available, int) else 0,
        )

    def _names(self) -> dict[str, frozenset[str]]:
        """The names of the products that were read, then those of the rest of the shop."""
        names: dict[str, set[str]] = {}
        for slug, record in self.products.items():
            for run in _name_runs(record.name):
                names.setdefault(run, set()).add(slug)
        others: dict[str, set[str]] = {}
        for slug, name in self.catalogue.items():
            if slug not in self.products:
                for run in _name_runs(name):
                    others.setdefault(run, set()).add(slug)
        names = others | names
        names |= {sku.casefold(): {slug} for sku, slug in self.skus.items()}
        return {name: frozenset(slugs) for name, slugs in names.items()}

    def _called(self, slug: str) -> str:
        known = self.products.get(slug)
        return known.name if known else self.catalogue.get(slug, "")

    def _mentions(self, text: str) -> list[Mention]:
        names = self._names()
        if not names:
            return []
        pattern = re.compile(
            r"(?<![\w-])(?:"
            + "|".join(re.escape(name) for name in sorted(names, key=len, reverse=True))
            + r")(?![\w-])",
            re.IGNORECASE,
        )
        return [
            Mention(found.start(), found.end(), names[found[0].casefold()])
            for found in pattern.finditer(text)
            if not found[0][0].islower() and found[0].casefold() in names
        ]

    def unbacked(self, sentence: str) -> Kind | None:
        """What the sentence states that no record of this turn backs."""
        if len(sentence) > 1000:  # An answer has at most 80 words.
            return "length"
        text = clear_amounts(sentence.translate(str.maketrans("", "", "*_`~")))
        if _warranty.search(text) and _length_of_time.search(text):
            return "warranty"
        for clause in _clause.split(text):
            if (
                _percent.search(clause)
                and not _measured.search(clause)
                or _offer.search(clause)
                and not _not_offered.search(clause)
            ):
                return "offer"
        parts: list[tuple[int, list[frozenset[str]]]] = []
        mentions = self._mentions(text)
        for index, mention in enumerate(mentions):
            before = text[mentions[index - 1].end : mention.start] if index else "."
            if _joined.fullmatch(before):
                parts[-1][1].append(mention.slugs)
            else:
                parts.append((mention.start if parts else 0, [mention.slugs]))
        for mention in mentions:
            number = _other_number.match(text, mention.end)
            if number and not any(
                re.search(rf"\b{number[1]}\b", self._called(slug))
                for slug in mention.slugs
            ):
                return "product"
            text = _blank(text, mention.start, mention.end)
        fallback = self.focus or (
            next(iter(self.products)) if len(self.products) == 1 else None
        )
        if not parts:
            subject = None if _other.search(text) else fallback
            parts = [(0, [frozenset({subject})] if subject else [])]
        asked = text.rstrip().endswith("?")
        values: list[Decimal | None] = []
        priced: set[int] = set()
        unmarked = text
        for match in _amount.finditer(unmarked):
            part = max(
                i for i, (start, _) in enumerate(parts) if start <= match.start()
            )
            subjects = {slug for slugs in parts[part][1] for slug in slugs}
            mark = " "
            if not self._budget(unmarked, match, subjects):
                mark = chr(0xE000 + len(values))
                values.append(amount(match))
                priced.add(part)
            text = _blank(text, match.start(), match.end(), mark)
        if _ungrounded_amount.search(text) or (
            priced and _compared.search(text) and 1 < len(parts) != len(priced)
        ):
            return "price"
        ends = [*(start for start, _ in parts[1:]), len(text)]
        kinds = [
            self._part(text[start:end], named, values, asked, bool(mentions))
            for (start, named), end in zip(parts, ends, strict=True)
        ]
        named = {slugs for _, group in parts for slugs in group}
        if mentions:
            (only, *others) = named
            self.focus = next(iter(only)) if not others and len(only) == 1 else None
        return next((kind for kind in kinds if kind), None)

    def _budget(self, text: str, match: re.Match[str], subjects: set[str]) -> bool:
        """The visitor's own amount passes as a limit, never as a price or a discount."""
        value = amount(match)
        if value not in self.budgets or _reduction.search(text):
            return False
        opening = re.split(r"[;:]|,(?!\d)", text[: match.start()])[-1]
        if _money_first.fullmatch(opening) and _goes_on.match(text, match.end()):
            return True
        words = list(_limit.finditer(text[max(0, match.start() - 24) : match.start()]))
        if not words:
            return False
        if words[-1]["budget"] or _nothing_found.search(
            re.split(r"[,;:]", text[: match.start()])[-1]
        ):
            return True
        # "Under 10 million" is a claim about a product: a price read this turn must agree.
        return any(
            price <= value if words[-1]["under"] else price >= value
            for slug in subjects or self.products
            if slug in self.products
            for price in self.products[slug].prices
        )

    def _part(
        self,
        text: str,
        named: list[frozenset[str]],
        values: list[Decimal | None],
        asked: bool,
        mentioned: bool,
    ) -> Kind | None:
        certain = [next(iter(slugs)) for slugs in named if len(slugs) == 1]
        unread = any(not slugs & self.products.keys() for slugs in named)
        records = [self.products[slug] for slug in certain if slug in self.products]
        if len(records) != len(named):
            records = []
        sizes: set[str] = set()
        for clause in _clause.split(_list_comma.sub(" / ", text)):
            told = sizes_in(clause)
            sizes = told or sizes
            kind: Kind | None = None
            if re.search("[\ue000-\uf8ff]", clause) and not (
                records
                and all(
                    self._prices_hold(clause, record, sizes, values)
                    for record in records
                )
            ):
                kind = "price"
            elif not self._counts_hold(clause, records, sizes):
                kind = "stock"
            elif not asked and not _condition.search(clause):
                if not self._stock_holds(clause, records, sizes, mentioned):
                    kind = "stock"
                elif told and not self._sizes_hold(clause, records, told):
                    kind = "size"
            if kind and unread:
                return "product"
            if kind:
                return kind
            if self._claims(clause) and self._stranger(text, records):
                return "product"
        return None

    def _claims(self, clause: str) -> bool:
        return bool(
            re.search("[\ue000-\uf8ff]", clause)
            or _in_stock.search(clause)
            or (_stock_words.search(clause) and _count.search(clause))
        )

    def _stranger(self, text: str, records: list[Record]) -> bool:
        """A name that is in no record: the price beside it is not that product's."""
        for store in _stores.values():
            text = store.sub(" ", text)
        for found in _unknown_name.finditer(text):
            words = [
                word
                for word in found[0].rstrip(".").split()
                if word.casefold() not in _plain_words and not _size.fullmatch(word)
            ]
            names = [word for word in words if word[0].isalpha()]
            opens = re.search(r"(?:^|[.,:;(])\s*$", text[: found.start()])
            priced = re.match(r"\s+(?:giá|costs?)\b", text[found.end() :])
            if not names or (opens and len(names) < 2 and not priced):
                continue  # "Còn 7" and "Only 7" open a sentence, they name nothing.
            name = " ".join(words).casefold()
            if not any(
                name in record.told
                or (opens and len(words) > 1 and name.partition(" ")[2] in record.told)
                for record in records
            ):
                return True
        return False

    def _chosen(self, record: Record, text: str, sizes: set[str]) -> list[Item]:
        said = text.casefold()
        finishes = {item.finish for item in record.items if item.finish}
        finishes = {finish for finish in finishes if finish in said}
        finishes = {
            finish
            for finish in finishes
            if not any(finish != other and finish in other for other in finishes)
        }
        return [
            item
            for item in record.items
            if (not sizes or sizes & item.sizes)
            and (not finishes or item.finish in finishes)
        ]

    def _prices_hold(
        self, clause: str, record: Record, sizes: set[str], values: list[Decimal | None]
    ) -> bool:
        chosen = self._chosen(record, clause, sizes)
        prices = (
            {item.price for item in chosen}
            if 0 < len(chosen) < len(record.items)
            else record.prices
        )
        return all(
            values[ord(mark) - 0xE000] in prices
            for mark in re.findall("[\ue000-\uf8ff]", clause)
        )

    def _left(
        self,
        record: Record,
        clause: str,
        sizes: set[str],
        stores: set[str],
        *,
        exact: bool = True,
    ) -> int | None:
        """How many are recorded for the options that the clause names, in these stores."""
        chosen = self._chosen(record, clause, sizes)
        if stores:
            counts = {
                sum(self.stores.get((item.sku, store), 0) for store in stores)
                for item in chosen
                if any((item.sku, store) in self.stores for store in stores)
            }
            return counts.pop() if len(counts) == 1 else None
        if len(chosen) == len(record.items):
            return record.available
        seen = sum(item.available for item in chosen)
        return seen if record.complete or (seen and not exact) else None

    def _counts_hold(self, clause: str, records: list[Record], sizes: set[str]) -> bool:
        clause = _numbered_size.sub(" ", clause)
        if not _stores_in(clause) and not _stock_words.search(clause):
            return True
        for piece in _by_store(clause):
            for match in _count.finditer(piece):
                said = next(value for value in match.groups() if value).casefold()
                count = _counts.get(said) or int(said)
                if not records or any(
                    self._left(record, clause, sizes, _stores_in(piece)) != count
                    for record in records
                ):
                    return False
        return True

    def _sizes_hold(self, clause: str, records: list[Record], told: set[str]) -> bool:
        if _absent.search(clause):
            return bool(records) and all(
                record.items
                and record.complete
                and not sum(
                    item.available for item in self._chosen(record, clause, {size})
                )
                for record in records
                for size in told
            )
        if _recommended.search(clause) or not records:
            return told <= self.fitting or (
                not _recommended.search(clause) and told <= self.charted
            )
        return all(told <= record.sizes | self.fitting for record in records)

    def _stock_holds(
        self, clause: str, records: list[Record], sizes: set[str], named: bool
    ) -> bool:
        gone = bool(_sold_out.search(clause))
        if not gone and not _in_stock.search(clause):
            return True
        if _none_of_a_group.search(clause):
            if not named:
                return True
            gone = True
        stores = _stores_in(clause)
        if not records:
            if named or sizes or stores:
                return False
            if _nothing_found.search(clause):
                return True
            records = [self.products[slug] for slug in self.latest]
        for record in records:
            for size, store in product(sizes or {""}, stores or {""}):
                left = self._left(
                    record,
                    clause,
                    {size} if size else set(),
                    {store} if store else set(),
                    exact=False,
                )
                if left is None or (left == 0) != gone:
                    return False
        return bool(records)


def _stores_in(text: str) -> set[str]:
    return {name for name, words in _stores.items() if words.search(text)}


def _by_store(clause: str) -> list[str]:
    """Cut "2 in Hanoi and 1 in Saigon" so that each count stands with its own store."""
    stores = list(re.finditer(_any_store, clause, re.IGNORECASE))
    count = _count.search(clause)
    if len(stores) < 2 or count is None:
        return [clause]
    count_first = count.start() < stores[0].start()
    cuts = [found.end() if count_first else found.start() for found in stores]
    cuts = [0, *(cuts[:-1] if count_first else cuts[1:]), len(clause)]
    pieces: list[str] = []
    waiting = ""
    for start, end in pairwise(cuts):
        piece = clause[start:end]
        if _count.search(piece):
            pieces.append(waiting + piece)
            waiting = ""
        elif count_first:
            pieces[-1] += piece
        else:
            waiting += piece
    return pieces


def cast_list(value: JsonValue) -> Iterator[JsonValue]:
    if isinstance(value, list):
        yield from value


def _blank(text: str, start: int, end: int, mark: str = " ") -> str:
    return text[:start] + mark + " " * (end - start - 1) + text[end:]
