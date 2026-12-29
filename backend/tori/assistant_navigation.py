import re
from typing import Annotated

from anthropic.types import ToolParam
from pydantic import Field, StrictBool, ValidationError
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from tori.assistant import Input
from tori.assistant_shop import goods, named_in
from tori.assistant_tools import Slug
from tori.catalogue import Language
from tori.db import database_engine
from tori.models import Product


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


def navigation_args(
    name: str, raw: object, message: str, locale: Language
) -> dict[str, object] | None:
    if re.search(
        r"\b(don.t|do not|never|without|đừng|không|đừng)\b", message, re.IGNORECASE
    ):
        return None
    try:
        action = navigation[name][0].model_validate(raw)
    except ValidationError:
        return None
    if isinstance(action, BikeFilters):
        if not re.search(r"\b(filter|show|lọc|hiện|xem)\b", message, re.IGNORECASE):
            return None
        if (
            action.in_stock is False
            or action.in_stock
            and not re.search(r"\b(in stock|còn hàng|còn xe)\b", message, re.IGNORECASE)
        ):
            return None
        if action.max_price_vnd is not None:
            prices = re.findall(
                r"\b(?:under|below|up to|dưới|tối đa)\s+(\d{1,3})(?:\s*)(?:million|triệu|m)\b",
                message,
                re.IGNORECASE,
            )
            if not any(
                int(price) * 1_000_000 == action.max_price_vnd for price in prices
            ):
                return None
        return action.model_dump(exclude_none=True) or None
    verb = (
        r"\b(compare|so sánh)\b"
        if isinstance(action, CompareBikes)
        else r"\b(open|show|mở|xem)\b"
    )
    if not re.search(verb, message, re.IGNORECASE):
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
        named = named_in(message, goods(db, locale))
        allowed = set(
            db.scalars(
                select(Product.slug).where(
                    Product.kind == "bike",
                    Product.lifecycle == "active",
                    Product.slug.in_(named),
                )
            )
        )
    return action.model_dump() if set(slugs) <= allowed else None
