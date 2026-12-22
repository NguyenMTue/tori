"""The Android app reads these parts of the API. Its own test compares its classes with the saved copy.

Write the copy again after a wanted change: uv run --locked python -m tests.test_mobile_contract
Then run the tests in mobile/ and change the app's classes to match.
"""

import json
from pathlib import Path
from typing import Any

from tori.main import app

copy = Path(__file__).parents[2] / "mobile/app/src/test/resources/openapi.json"
paths = (
    "/api/bikes",
    "/api/bikes/{slug}",
    "/api/stores",
    "/api/stock",
    "/api/zones",
    "/api/pickup-slots",
)


def bare(node: Any) -> Any:
    """Keep what a reader of the answer depends on: names, types and nullability."""
    if isinstance(node, dict):
        return {
            key: {name: bare(item) for name, item in value.items()}
            if key == "properties"
            else bare(value)
            for key, value in node.items()
            if key in ("type", "anyOf", "items", "properties", "required", "$ref")
        }
    return [bare(item) for item in node] if isinstance(node, list) else node


def contract() -> dict[str, Any]:
    spec = app.openapi()
    everything = spec["components"]["schemas"]
    answers = {
        path: bare(
            spec["paths"][path]["get"]["responses"]["200"]["content"][
                "application/json"
            ]["schema"]
        )
        for path in paths
    }
    schemas: dict[str, Any] = {}
    text = json.dumps(answers)
    while missing := [
        name
        for name in everything
        if name not in schemas and f'schemas/{name}"' in text
    ]:
        schemas |= {name: bare(everything[name]) for name in missing}
        text = json.dumps([answers, schemas])
    return {
        "parameters": {
            path: {
                item["name"]: item["required"]
                for item in spec["paths"][path]["get"].get("parameters", [])
            }
            for path in paths
        },
        "answers": answers,
        "schemas": schemas,
    }


def test_the_app_can_still_read_the_api() -> None:
    saved, now = json.loads(copy.read_text(encoding="utf-8")), contract()
    assert now["answers"] == saved["answers"]
    for path, names in saved["parameters"].items():
        current = now["parameters"][path]
        assert names.items() <= current.items(), path
        # A new parameter that must be sent would refuse every installed app.
        assert not [name for name in current.keys() - names.keys() if current[name]]
    for name, schema in saved["schemas"].items():
        current = now["schemas"][name]
        for field, kind in schema["properties"].items():
            assert current["properties"].get(field) == kind, f"{name}.{field}"
        assert set(schema.get("required", [])) <= set(current.get("required", []))


if __name__ == "__main__":
    copy.parent.mkdir(parents=True, exist_ok=True)
    copy.write_text(
        json.dumps(contract(), indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
