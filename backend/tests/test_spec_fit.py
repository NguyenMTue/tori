import json
from pathlib import Path

import pytest

from tori.models import Product
from tori.spec_fit import placement, specification_fit

records = {
    record["id"]: record
    for record in json.loads(
        (Path(__file__).parents[1] / "data" / "catalogue-real.json").read_text()
    )
}


def product(slug: str) -> Product:
    record = records[slug]
    return Product(
        slug=slug,
        category=record["category"],
        specs=record.get("specs") or {},
        provenance=record,
    )


@pytest.mark.parametrize(
    ("bike", "item", "result", "reason"),
    [
        (
            "trek-fx-2-gen-4",
            "jett-alloy-rear-rack",
            "fits_by_specification",
            "specifications_match",
        ),
        (
            "trek-fx-2-gen-4",
            "jett-alloy-rear-kickstand",
            "fits_by_specification",
            "specifications_match",
        ),
        # 2-bolt plate size is not stated, only "kickstand mount".
        (
            "trek-fx-2-gen-4",
            "jett-rear-40mm-2-bolt-kickstand",
            "unknown",
            "kickstand_plate_unknown",
        ),
        # Narrower than the stock 700x35: rim width is not compared.
        (
            "trek-fx-2-gen-4",
            "maxxis-pursuer-700x28c",
            "unknown",
            "rim_width_not_checked",
        ),
        (
            "giant-defy-advanced-2",
            "maxxis-ikon-29x2-20",
            "does_not_fit",
            "wider_than_frame_clearance",
        ),
        # Presta tube in a Schrader rim: the rim drilling is not stated.
        ("trek-fx-2-gen-4", "tubolito-tubo-road-700c", "unknown", "valve_differs"),
        (
            "trek-fx-2-gen-4",
            "schwalbe-tube-19l",
            "does_not_fit",
            "tyre_width_out_of_range",
        ),
        (
            "trek-fx-2-gen-4",
            "jett-triple-compound-72mm-brake-pads",
            "does_not_fit",
            "brake_system_mismatch",
        ),
        (
            "trek-fx-2-gen-4",
            "jett-road-brake-cable",
            "does_not_fit",
            "hydraulic_brakes",
        ),
        (
            "trek-fx-2-gen-4",
            "sram-xx-sl-eagle-transmission-chain",
            "does_not_fit",
            "speed_mismatch",
        ),
        # Seat tube diameter is not in the bike specs.
        (
            "trek-fx-2-gen-4",
            "thule-yepp-2-maxi-frame-mount",
            "unknown",
            "host_specification_missing",
        ),
        (
            "trek-fx-2-gen-4",
            "thule-yepp-2-maxi-rack-mount",
            "unknown",
            "rack_load_unverified",
        ),
        (
            "trek-fx-2-gen-4",
            "jett-gear-cable",
            "unknown",
            "attachment_specification_missing",
        ),
        (
            "giant-defy-advanced-2",
            "thule-yepp-2-maxi-frame-mount",
            "does_not_fit",
            "carbon_frame",
        ),
        (
            "giant-defy-advanced-2",
            "jett-alloy-rear-kickstand",
            "unknown",
            "clamp_on_carbon_frame",
        ),
        (
            "specialized-diverge-4-pro-ltd-sram-red-xplr",
            "sram-hrd-disc-brake-pads",
            "fits_by_specification",
            "specifications_match",
        ),
        (
            "specialized-diverge-4-pro-ltd-sram-red-xplr",
            "jett-gear-cable",
            "does_not_fit",
            "electronic_shifting",
        ),
        (
            "giant-escape-disc-2",
            "giant-escape-fender-set",
            "fits_by_specification",
            "specifications_match",
        ),
        (
            "trek-fx-2-gen-4",
            "giant-escape-fender-set",
            "unknown",
            "outside_listed_bike_range",
        ),
    ],
)
def test_specification_fit(bike: str, item: str, result: str, reason: str) -> None:
    placed = placement(product(item))
    assert placed is not None
    decision = specification_fit(placed[1], product(bike), product(item))
    assert (decision.result, decision.reason) == (result, reason)
    if result != "unknown":
        assert decision.host_spec or decision.attachment_spec


def test_rim_pads_on_rim_brakes_stay_unknown() -> None:
    """Pads that only say "rim" are too vague for a specification verdict."""
    bike = Product(
        slug="rim-bike",
        category="city",
        specs={"Brakes": "Tektro alloy linear pull"},
        provenance={},
    )
    decision = specification_fit(
        "brake_pad", bike, product("jett-triple-compound-72mm-brake-pads")
    )
    assert (decision.result, decision.reason) == ("unknown", "pad_type_unspecified")


def test_missing_specs_are_never_a_conflict() -> None:
    bare = Product(slug="bare", category="city", specs={}, provenance={})
    for slug in records:
        item = product(slug)
        placed = placement(item)
        if placed is not None:
            assert specification_fit(placed[1], bare, item).result == "unknown", slug
    assert placement(product("trek-fx-2-gen-4")) is None


def test_tyre_of_the_stock_size_fits() -> None:
    bike = Product(slug="bike", category="road", specs={"Tyres": "Some tyre 700x28c"})
    tyre = product("maxxis-pursuer-700x28c")
    decision = specification_fit("tyre", bike, tyre)
    assert (decision.result, decision.reason) == (
        "fits_by_specification",
        "specifications_match",
    )
