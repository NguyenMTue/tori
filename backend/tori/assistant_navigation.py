import re
from typing import Annotated

from anthropic.types import ToolParam
from pydantic import Field, StrictBool, ValidationError
from sqlalchemy import text
from sqlalchemy.orm import Session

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
    r"^(?:please |could you |can you |hãy |giúp mình )|(?: giúp mình| cho mình| please)$"
)
_price = r"(?:under|below|up to|dưới|tối đa) (?P<price>\d{1,3})\s*(?:million|triệu|m)(?: vnd| đồng)?"
_stock = r"(?:in stock|còn hàng|còn xe)"
_filter = re.compile(
    rf"(?:filter|show|lọc|hiện|cho mình xem) (?:the )?(?P<leading>in-stock )?(?:bikes|bicycles|xe đạp|xe)"
    rf"(?: (?P<stock>{_stock}))?(?: (?:and |và )?{_price})?(?: (?P<trailing>{_stock}))?"
)
_verbs = {"compare_bikes": r"compare|so sánh", "open_bike": r"open|mở"}


def navigation_args(
    name: str, raw: object, message: str, locale: Language
) -> dict[str, object] | None:
    request = _courtesy.sub("", " ".join(message.casefold().split()).rstrip(".!?"))
    try:
        action = navigation[name][0].model_validate(raw)
    except ValidationError:
        return None
    if isinstance(action, BikeFilters):
        if not (matched := _filter.fullmatch(request)):
            return None
        stock = (
            True
            if any(matched[key] for key in ("leading", "stock", "trailing"))
            else None
        )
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
    with Session(database_engine()) as db:
        db.execute(text("SET LOCAL statement_timeout = '2s'"))
        names = {
            str(item["slug"]): str(item["name"]).casefold()
            for item in goods(db, locale)
            if item["kind"] == "bike"
        }
    if any(slug not in names for slug in slugs):
        return None
    labels = [re.escape(names[slug]) for slug in slugs]
    if len(set(labels)) != len(labels) or any(
        list(names.values()).count(names[slug]) != 1 for slug in slugs
    ):
        return None
    separator = r"(?:,\s*(?:(?:and|và) )?| (?:and|và|với|vs\.?) )"
    return (
        action.model_dump()
        if re.fullmatch(separator.join(labels), matched[1])
        else None
    )
