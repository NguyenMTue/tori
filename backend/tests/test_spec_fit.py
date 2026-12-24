import json
from pathlib import Path

import pytest

from tori.models import Product
from tori.spec_fit import lines, mounting, placement, specification_fit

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
        # "Seat Binder Bolt-type" is no T-Type drivetrain; the bike has 8 speeds.
        (
            "specialized-sirrus-x-2-0",
            "sram-xx-sl-eagle-transmission-chain",
            "does_not_fit",
            "speed_mismatch",
        ),
        # "Material: Carbon (CF)" with no frame line naming the material.
        (
            "canyon-endurace-cf-6",
            "jett-alloy-rear-kickstand",
            "unknown",
            "clamp_on_carbon_frame",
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


# Every pair the catalogue specs call a fit, reviewed by hand: (item, bikes).
reviewed_fits = {
    "bontrager-handlebar-water-bottle-cage-clamp": {
        "giant-escape-disc-2",
        "giant-talon-1",
        "giant-talon-20-lite",
        "liv-devote-2",
        "specialized-chisel-comp",
        "specialized-p-4",
        "specialized-sirrus-x-2-0",
        "specialized-tarmac-sl9-comp-shimano-105-di2",
        "trek-marlin-6-gen-3",
    },
    "giant-escape-fender-set": {
        "giant-escape-disc-2",
    },
    "jett-alloy-rear-kickstand": {
        "giant-escape-disc-2",
        "liv-devote-2",
        "specialized-p-4",
        "trek-checkpoint-alr-5-gen-3",
        "trek-domane-al-2-gen-4",
        "trek-fx-2-gen-4",
    },
    "jett-alloy-rear-rack": {
        "specialized-sirrus-x-2-0",
        "trek-checkpoint-alr-5-gen-3",
        "trek-fx-2-gen-4",
    },
    "jett-handlebar-phone-holder": {
        "giant-escape-disc-2",
        "giant-talon-1",
        "giant-talon-20-lite",
        "liv-devote-2",
        "specialized-chisel-comp",
        "specialized-p-4",
        "specialized-sirrus-x-2-0",
        "specialized-tarmac-sl9-comp-shimano-105-di2",
        "trek-marlin-6-gen-3",
        "trek-precaliber-20-7-speed",
    },
    "jett-road-brake-cable": {
        "liv-devote-2",
        "trek-domane-al-2-gen-4",
    },
    "sram-hrd-disc-brake-pads": {
        "specialized-diverge-4-pro-ltd-sram-red-xplr",
    },
    "topeak-cagemount": {
        "giant-escape-disc-2",
        "giant-talon-1",
        "giant-talon-20-lite",
        "liv-devote-2",
        "specialized-chisel-comp",
        "specialized-p-4",
        "specialized-sirrus-x-2-0",
        "specialized-tarmac-sl9-comp-shimano-105-di2",
        "trek-marlin-6-gen-3",
        "trek-precaliber-20-7-speed",
    },
    "tubolito-tubo-road-700c": {
        "trek-domane-al-2-gen-4",
    },
}


def test_every_fit_on_a_catalogue_bike_is_backed_by_data() -> None:
    """Each catalogue bike against each bench item: a fit quotes both specs."""
    fits: dict[str, set[str]] = {}
    for bike_slug, record in records.items():
        if record["department"] != "bikes":
            continue
        bike = product(bike_slug)
        values = [text for _, text in lines(bike.specs)] + [bike_slug]
        for item_slug in records:
            item = product(item_slug)
            placed = placement(item)
            if placed is None:
                continue
            decision = specification_fit(placed[1], bike, item)
            if decision.result != "fits_by_specification":
                continue
            fits.setdefault(item_slug, set()).add(bike_slug)
            assert decision.host_spec and decision.attachment_spec, (
                bike_slug,
                item_slug,
            )
            quoted = decision.host_spec.partition(": ")[2] or decision.host_spec
            assert any(
                part in text for text in values for part in quoted.split("…") if part
            ), (bike_slug, item_slug)
            key = decision.attachment_spec.partition(":")[0]
            assert key in {**(item.specs or {}), **mounting(item)}, (
                bike_slug,
                item_slug,
            )
    assert fits == reviewed_fits


@pytest.mark.parametrize(
    ("interface", "item"),
    [
        ("brake_cable", "jett-alloy-rear-rack"),
        ("rack_mount", "jett-road-brake-cable"),
        ("kickstand_mount", "jett-alloy-rear-rack"),
        ("brake_cable", "jett-gear-cable"),
    ],
)
def test_an_interface_the_item_does_not_have_stays_unknown(
    interface: str, item: str
) -> None:
    """Setups take the interface from the client, so it is checked against the item."""
    decision = specification_fit(interface, product("trek-fx-2-gen-4"), product(item))
    assert (decision.result, decision.reason) == (
        "unknown",
        "interface_not_item_category",
    )
