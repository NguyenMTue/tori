from typing import Annotated, Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel

router = APIRouter()
ChartKey = Literal["city", "road", "mountain", "gravel"]


class SizeRange(BaseModel):
    size: str
    min_cm: int
    max_cm: int


class Chart(BaseModel):
    name: str
    source_url: str
    ranges: list[SizeRange]


class Result(BaseModel):
    chart: Chart
    matches: list[SizeRange]
    overlap: bool
    borderline_sizes: list[str]


def chart(name: str, slug: str, rows: list[tuple[str, int, int]]) -> Chart:
    return Chart(
        name=name,
        source_url=f"https://www.giant-bicycles.com/us/{slug}",
        ranges=[
            SizeRange(size=size, min_cm=low, max_cm=high) for size, low, high in rows
        ],
    )


# Manufacturer's US sizing guides, verified 2026-12-15.
charts: dict[ChartKey, Chart] = {
    "city": chart(
        "Giant Escape Disc 2 (2025)",
        "escape-disc-2-2025",
        [("S", 160, 170), ("M", 170, 180), ("L", 180, 190), ("XL", 190, 200)],
    ),
    "road": chart(
        "Giant Defy Advanced 2 (2026)",
        "defy-advanced-2",
        [
            ("XS", 160, 168),
            ("S", 166, 174),
            ("M", 172, 180),
            ("ML", 178, 186),
            ("L", 184, 192),
            ("XL", 190, 198),
        ],
    ),
    "mountain": chart(
        "Giant Talon 1 (2027)",
        "talon-1-2027",
        [
            ('XS (27.5")', 155, 166),
            ('S (29")', 163, 172),
            ('M (29")', 169, 179),
            ('L (29")', 176, 186),
            ('XL (29")', 183, 193),
        ],
    ),
    "gravel": chart(
        "Giant Revolt 2 (2026)",
        "revolt-2",
        [
            ("XS", 155, 166),
            ("S", 159, 171),
            ("M", 169, 181),
            ("ML", 174, 186),
            ("L", 179, 191),
            ("XL", 189, 200),
        ],
    ),
}


@router.get("/fit")
def find_fit(
    model: ChartKey,
    height_cm: Annotated[float, Query(gt=0, allow_inf_nan=False)],
) -> Result:
    reference = charts[model]
    matches = [row for row in reference.ranges if row.min_cm <= height_cm <= row.max_cm]
    return Result(
        chart=reference,
        matches=matches,
        overlap=len(matches) > 1,
        borderline_sizes=[
            row.size for row in matches if height_cm in (row.min_cm, row.max_cm)
        ],
    )
