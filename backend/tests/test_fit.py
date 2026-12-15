import pytest
from fastapi.testclient import TestClient

from tori.main import app


@pytest.mark.parametrize(
    ("model", "height", "sizes", "borderline"),
    [
        ("city", 159.99, [], []),
        ("city", 160, ["S"], ["S"]),
        ("city", 169.99, ["S"], []),
        ("city", 170, ["S", "M"], ["S", "M"]),
        ("city", 170.01, ["M"], []),
        ("city", 200, ["XL"], ["XL"]),
        ("city", 200.01, [], []),
        ("road", 166, ["XS", "S"], ["S"]),
        ("road", 167.5, ["XS", "S"], []),
        ("gravel", 180, ["M", "ML", "L"], []),
        ("mountain", 155, ['XS (27.5")'], ['XS (27.5")']),
    ],
)
def test_published_boundaries(
    model: str, height: float, sizes: list[str], borderline: list[str]
) -> None:
    response = TestClient(app).get(
        "/api/fit", params={"model": model, "height_cm": height}
    )
    assert response.status_code == 200
    result = response.json()
    assert [row["size"] for row in result["matches"]] == sizes
    assert result["overlap"] == (len(sizes) > 1)
    assert result["borderline_sizes"] == borderline
    assert result["chart"]["source_url"].startswith(
        "https://www.giant-bicycles.com/us/"
    )


@pytest.mark.parametrize("height", ["-", "nan", "inf", "0", "-1"])
def test_invalid_height(height: str) -> None:
    assert (
        TestClient(app)
        .get("/api/fit", params={"model": "road", "height_cm": height})
        .status_code
        == 422
    )
