import re
from typing import Annotated

from anthropic.types import ToolParam
from pydantic import Field, StrictBool, ValidationError
from sqlalchemy import text
from sqlalchemy.orm import Session

from tori.accents import fold
from tori.assistant import Input
from tori.assistant_shop import goods
from tori.assistant_tools import Slug
from tori.catalogue import Language
from tori.db import database_engine


class BikeFilters(Input):
    max_price_vnd: (
        Annotated[int, Field(strict=True, ge=100_000, le=200_000_000)] | None
    ) = None
    in_stock: StrictBool | None = None


class CompareBikes(Input):
    bikes: Annotated[list[Slug], Field(min_length=2, max_length=3)]


class OpenBike(Input):
    bike: Slug


navigation: dict[str, tuple[type[Input], str]] = {
    "filter_bikes": (
        BikeFilters,
        "Apply only the price and in-stock filters the visitor explicitly asked to see.",
    ),
    "compare_bikes": (
        CompareBikes,
        "Open a comparison of the two or three bicycles the visitor explicitly named and asked to compare.",
    ),
    "open_bike": (
        OpenBike,
        "Open the product page of the bicycle the visitor explicitly named and asked to open.",
    ),
}


def navigation_tools() -> list[ToolParam]:
    return [
        {
            "name": name,
            "input_schema": shape.model_json_schema(),
            "description": description,
        }
        for name, (shape, description) in navigation.items()
    ]


_courtesy = re.compile(
    r"^(?:please |could you |can you |hay |giup minh )"
    r"|(?: (?:giup|cho) (?:minh|em|toi)| nhe|,? please| for me)$"
)
_price = (
    r"(?:(?:tam )?duoi|toi da|re hon|under|below|up to|less than|cheaper than) "
    r"(?P<price>[0-9]{1,3})\s*(?:million|trieu|tr|m)(?: vnd| dong)?"
)
_stock = r"(?:in[- ]stock|con hang|con xe)"
_filter = re.compile(
    r"(?:(?:filter|show(?: me)?|find(?: me)?|look for|loc|hien|tim|xem|cho (?:minh|em|toi) xem) "
    r"|(?P<availability>co |do you have |are there )|(?:any |what |which )?)"
    r"(?:(?:the|any|some|may|nhung|cac) )?(?P<leading>in-stock )?"
    r"(?:bikes|bicycles|xe dap|xe)(?: nao)?(?: are| do you have)?"
    rf"(?: (?P<stock>{_stock}))?(?: (?:and |va )?{_price})?(?: (?:and |va )?(?P<trailing>{_stock}))?"
    rf"(?(availability)(?: khong)?)"
)
_verbs = {
    "compare_bikes": r"compare(?: for me)?(?: the)?|so sanh(?: giup (?:minh|em|toi))?",
    "open_bike": r"open|mo",
}
_separator = re.compile(r"(?:,\s*(?:(?:and|va) )?| (?:and|va|voi|with|vs\.?) )")


def _bike_names(locale: Language) -> dict[str, str]:
    with Session(database_engine()) as db:
        db.execute(text("SET LOCAL statement_timeout = '2s'"))
        return {
            str(item["slug"]): " ".join(fold(str(item["name"])).split())
            for item in goods(db, locale)
            if item["kind"] == "bike"
        }


def navigation_args(
    name: str, raw: object, message: str, locale: Language
) -> dict[str, object] | None:
    request = _courtesy.sub("", " ".join(fold(message).split()).rstrip(".!?"))
    try:
        action = navigation[name][0].model_validate(raw)
    except ValidationError:
        return None
    if isinstance(action, BikeFilters):
        if not (matched := _filter.fullmatch(request)):
            return None
        stock_count = sum(
            bool(matched[key]) for key in ("leading", "stock", "trailing")
        )
        if stock_count > 1:
            return None
        stock = True if stock_count else None
        price = int(matched["price"]) * 1_000_000 if matched["price"] else None
        if action.in_stock is not stock or action.max_price_vnd != price:
            return None
        return action.model_dump(exclude_none=True) or None
    if not (matched := re.fullmatch(rf"(?:{_verbs[name]}) (.+)", request)):
        return None
    if isinstance(action, CompareBikes):
        slugs = action.bikes
    elif isinstance(action, OpenBike):
        slugs = [action.bike]
    else:
        return None
    if len(set(slugs)) != len(slugs):
        return None
    names = _bike_names(locale)
    if any(slug not in names for slug in slugs):
        return None
    full_names = [names[slug] for slug in slugs]
    if all(
        list(names.values()).count(label) == 1 for label in full_names
    ) and re.fullmatch(
        _separator.pattern.join(re.escape(label) for label in full_names), matched[1]
    ):
        return action.model_dump()
    if isinstance(action, OpenBike):
        return None
    labels = _separator.split(matched[1])
    if len(labels) != len(slugs):
        return None
    for label, slug in zip(labels, slugs, strict=True):
        candidates = [key for key, value in names.items() if label == value]
        if not candidates and len(label) >= 3 and any(char.isalpha() for char in label):
            pattern = re.compile(rf"(?<!\w){re.escape(label)}(?!\w)")
            candidates = [key for key, value in names.items() if pattern.search(value)]
        if candidates != [slug]:
            return None
    return action.model_dump()
