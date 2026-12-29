import os
from collections.abc import Iterator

import pytest
import test_checkout
from fake_claude import Server
from fastapi.testclient import TestClient
from httpx2 import Response
from sqlalchemy import delete, select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from test_checkout import headers, origin

from tori import assistant_ai, bench_advice
from tori.bench_advice import (
    BuildItemFact,
    BuildSummary,
    FitStatus,
    fallback_explanation,
    valid_explanation,
)
from tori.db import database_engine
from tori.demo import seed_demo
from tori.hardware_fit import Decision
from tori.main import app
from tori.models import (
    AssistantAddressKey,
    AssistantDailySpend,
    AssistantSetting,
    AssistantTurn,
    LoginLimit,
)

requires_db = pytest.mark.skipif(
    "TORI_TEST_DATABASE_URL" not in os.environ,
    reason="Set TORI_TEST_DATABASE_URL to a migrated disposable PostgreSQL database",
)


def make_summary(
    *,
    bike_name: str = "Trek FX 2 Gen 4",
    bike_price_vnd: int | None = 19_900_000,
    bike_price_varies: bool = False,
    bike_weight_grams: int | None = 11_810,
    bike_weight_note: str | None = None,
    total_price_vnd: int | None = 20_700_000,
    total_weight_grams: int | None = 12_490,
    known_weight_grams: int | None = None,
    weight_approximate: bool = True,
    missing_price_items: list[str] | None = None,
    missing_weight_items: list[str] | None = None,
    fit_status: FitStatus = "check_at_store",
    items: list[BuildItemFact] | None = None,
) -> BuildSummary:
    default_items = [
        BuildItemFact(
            slug="jett-alloy-rear-rack",
            name="Jett Alloy Rear Rack",
            price_vnd=800_000,
            weight_grams=680,
            weight_note=None,
            in_stock=True,
            fit=Decision(
                result="fits_by_specification",
                reason="specifications_match",
                host_spec="rack & mudguard mounts",
                attachment_spec="rack_standard: 26-29",
            ),
        )
    ]
    return BuildSummary(
        bike_slug="trek-fx-2-gen-4",
        bike_name=bike_name,
        bike_price_vnd=bike_price_vnd,
        bike_price_varies=bike_price_varies,
        bike_weight_grams=bike_weight_grams,
        bike_weight_note=bike_weight_note,
        total_price_vnd=total_price_vnd,
        total_weight_grams=total_weight_grams,
        known_weight_grams=known_weight_grams,
        weight_approximate=weight_approximate,
        missing_price_items=missing_price_items or [],
        missing_weight_items=missing_weight_items or [],
        fit_status=fit_status,
        items=default_items if items is None else items,
    )


def test_fallback_explanation_exact_and_approximate_weights_in_vi_and_en() -> None:
    approx = make_summary()
    vi_approx = fallback_explanation(approx, "vi")
    en_approx = fallback_explanation(approx, "en")
    assert "20.700.000 ₫" in vi_approx
    assert "12,49 kg" in vi_approx
    assert "tham khảo" in vi_approx
    assert valid_explanation(vi_approx, approx, "vi")
    assert "20,700,000 VND" in en_approx
    assert "12.49 kg" in en_approx
    assert "reference" in en_approx
    assert valid_explanation(en_approx, approx, "en")

    exact = make_summary(
        bike_weight_note=None,
        weight_approximate=False,
        bike_price_varies=True,
        fit_status="fits",
        items=[
            BuildItemFact(
                slug="topeak-cagemount",
                name="Topeak CageMount",
                price_vnd=250_000,
                weight_grams=45,
                weight_note=None,
                in_stock=True,
                fit=Decision(
                    result="fits", reason="interface_and_installation_verified"
                ),
            )
        ],
    )
    vi_exact = fallback_explanation(exact, "vi")
    en_exact = fallback_explanation(exact, "en")
    assert "từ 20.700.000 ₫" in vi_exact.lower()
    assert "12,49 kg" in vi_exact
    assert "vừa với xe" in vi_exact
    assert valid_explanation(vi_exact, exact, "vi")
    assert "from 20,700,000 VND" in en_exact
    assert "all 1 selected item(s) fit" in en_exact
    assert valid_explanation(en_exact, exact, "en")


def test_fallback_explanation_missing_weight_missing_price_and_fit_statuses() -> None:
    missing = make_summary(
        bike_name="Brompton C Line 4-speed",
        bike_price_vnd=None,
        total_price_vnd=None,
        bike_weight_grams=None,
        bike_weight_note="from 11.3 kg",
        total_weight_grams=None,
        known_weight_grams=680,
        weight_approximate=False,
        missing_price_items=["Brompton C Line 4-speed"],
        missing_weight_items=["Brompton C Line 4-speed"],
        fit_status="incompatible",
        items=[
            BuildItemFact(
                slug="jett-triple-compound-72mm-brake-pads",
                name="Jett Triple Compound 72 mm Rim Brake Pads",
                price_vnd=120_000,
                weight_grams=None,
                weight_note=None,
                in_stock=True,
                fit=Decision(result="does_not_fit", reason="brake_system_mismatch"),
            ),
            BuildItemFact(
                slug="giant-recon-tl-100",
                name="Giant Recon TL 100",
                price_vnd=600_000,
                weight_grams=33,
                weight_note=None,
                in_stock=True,
                fit=Decision(result="unknown", reason="host_specification_missing"),
            ),
        ],
    )
    vi_text = fallback_explanation(missing, "vi")
    en_text = fallback_explanation(missing, "en")
    assert "Tổng giá chưa biết" in vi_text
    assert "Tổng cân nặng chưa biết" in vi_text
    assert "từ 11,3 kg" in vi_text
    assert "from 11.3 kg" not in vi_text
    assert "680 g" in vi_text
    assert "không vừa ở Jett Triple Compound 72 mm Rim Brake Pads" in vi_text
    assert "chưa rõ độ vừa ở Giant Recon TL 100" in vi_text
    assert valid_explanation(vi_text, missing, "vi")

    assert "Total price is unknown" in en_text
    assert "Total weight is unknown" in en_text
    assert "from 11.3 kg" in en_text
    assert "does not fit: Jett Triple Compound 72 mm Rim Brake Pads" in en_text
    assert "unknown fit: Giant Recon TL 100" in en_text
    assert valid_explanation(en_text, missing, "en")

    ranged = make_summary(
        bike_weight_grams=None,
        bike_weight_note="11.2–11.8 kg",
        total_weight_grams=None,
        weight_approximate=False,
        missing_weight_items=["Trek FX 2 Gen 4"],
    )
    vi_range = fallback_explanation(ranged, "vi")
    en_range = fallback_explanation(ranged, "en")
    assert "11,2–11,8 kg" in vi_range
    assert "11.2–11.8 kg" in en_range
    assert valid_explanation(vi_range, ranged, "vi")
    assert valid_explanation(en_range, ranged, "en")

    no_items = make_summary(
        total_price_vnd=19_900_000,
        total_weight_grams=11_810,
        fit_status="no_items",
        items=[],
    )
    assert valid_explanation(fallback_explanation(no_items, "vi"), no_items, "vi")
    assert valid_explanation(fallback_explanation(no_items, "en"), no_items, "en")

    unknown_only = make_summary(
        fit_status="unknown",
        items=[
            BuildItemFact(
                slug="giant-recon-tl-100",
                name="Giant Recon TL 100",
                price_vnd=600_000,
                weight_grams=33,
                weight_note=None,
                in_stock=True,
                fit=Decision(result="unknown", reason="host_specification_missing"),
            )
        ],
    )
    assert valid_explanation(
        fallback_explanation(unknown_only, "vi"), unknown_only, "vi"
    )
    assert valid_explanation(
        fallback_explanation(unknown_only, "en"), unknown_only, "en"
    )


def test_fallback_explanation_model_figure_bike_with_missing_accessory_weight() -> None:
    partial = make_summary(
        bike_weight_grams=11_810,
        bike_weight_note=None,
        weight_approximate=True,
        total_weight_grams=None,
        known_weight_grams=11_810,
        missing_weight_items=["Giant Escape Fender Set"],
    )
    vi_text = fallback_explanation(partial, "vi")
    en_text = fallback_explanation(partial, "en")
    assert "model_figure" not in vi_text
    assert "model_figure" not in en_text
    assert "11,81 kg" in vi_text
    assert "11.81 kg" in en_text
    assert valid_explanation(vi_text, partial, "vi")
    assert valid_explanation(en_text, partial, "en")


def test_valid_explanation_guards_against_fabrication_and_omissions() -> None:
    approx = make_summary()
    assert valid_explanation(
        "Tổng giá bộ Trek FX 2 Gen 4 và Jett Alloy Rear Rack là 20.700.000 ₫. "
        "Tổng cân nặng khoảng 12,49 kg theo số liệu tham khảo của hãng. "
        "Phụ kiện hợp theo thông số và cửa hàng sẽ kiểm tra khi lắp.",
        approx,
        "vi",
    )
    assert valid_explanation(
        "The total price for Trek FX 2 Gen 4 and Jett Alloy Rear Rack is 20,700,000 VND. "
        "Total weight is about 12.49 kg based on the maker reference weight. "
        "The rack matches by specification and the store checks when fitted.",
        approx,
        "en",
    )
    # Fabricated weight / price / markdown / contact info / empty
    assert not valid_explanation("", approx, "vi")
    assert not valid_explanation("Xe nặng 9.5 kg và giá 20.700.000 ₫.", approx, "vi")
    assert not valid_explanation(
        "Tổng giá chỉ còn 15.000.000 ₫, nặng 12,49 kg.", approx, "vi"
    )
    assert not valid_explanation(
        "**Tổng giá:** 20.700.000 ₫, nặng 12,49 kg.", approx, "vi"
    )
    assert not valid_explanation(
        "Gọi 0901234567 để hỏi giá 20.700.000 ₫.", approx, "vi"
    )
    # Wrong language
    assert not valid_explanation("Tổng giá bộ xe là 20.700.000 ₫.", approx, "en")
    assert not valid_explanation(
        "Total build price is 20,700,000 VND and total weight is 12.49 kg.",
        approx,
        "vi",
    )
    # Using individual component numbers in place of build totals, or omitting totals
    assert not valid_explanation(
        "Tổng giá bộ xe là 19.900.000 ₫. Tổng cân nặng khoảng 12,49 kg. Phụ kiện hợp theo thông số.",
        approx,
        "vi",
    )
    assert not valid_explanation(
        "Tổng giá bộ xe là 20.700.000 ₫. Tổng cân nặng khoảng 680 g. Phụ kiện hợp theo thông số.",
        approx,
        "vi",
    )
    assert not valid_explanation(
        "Tổng giá bộ xe là 20.700.000 ₫. Phụ kiện hợp theo thông số.",
        approx,
        "vi",
    )
    assert not valid_explanation(
        "Tổng cân nặng khoảng 12,49 kg. Phụ kiện hợp theo thông số.",
        approx,
        "vi",
    )
    assert valid_explanation(
        "Tổng giá khoảng 20,7 triệu đồng, tổng cân nặng khoảng 12,49 kg. Phụ kiện hợp theo thông số.",
        approx,
        "vi",
    )
    assert valid_explanation(
        "Total price is VND 20,700,000 and total weight is 12.49 kg. The rack matches specs.",
        approx,
        "en",
    )

    # Missing weight must explicitly state unknown/missing weight
    missing = make_summary(
        bike_name="Giant Escape Disc 2",
        bike_weight_grams=None,
        bike_weight_note=None,
        total_weight_grams=None,
        missing_weight_items=["Giant Escape Disc 2"],
        weight_approximate=False,
    )
    assert not valid_explanation(
        "Tổng giá bộ xe là 20.700.000 ₫. Phụ kiện hợp theo thông số.",
        missing,
        "vi",
    )
    assert not valid_explanation(
        "Tổng giá là 20.700.000 ₫. Độ vừa chưa rõ.",
        missing,
        "vi",
    )
    assert valid_explanation(
        "Tổng giá bộ xe là 20.700.000 ₫. Tổng cân nặng chưa biết vì Giant Escape Disc 2 chưa có dữ liệu cân nặng. Phụ kiện hợp theo thông số.",
        missing,
        "vi",
    )


@pytest.fixture
def bench_client(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    if "TORI_TEST_DATABASE_URL" not in os.environ:
        pytest.skip(
            "Set TORI_TEST_DATABASE_URL to a migrated disposable PostgreSQL database"
        )
    monkeypatch.setenv("DATABASE_URL", os.environ["TORI_TEST_DATABASE_URL"])
    monkeypatch.setenv("APP_ORIGIN", origin)
    with Session(database_engine()) as db, db.begin():
        test_checkout.park_earlier_work(db)
        seed_demo(db)
        for table in (LoginLimit, AssistantAddressKey, AssistantTurn):
            db.execute(delete(table))
        db.execute(update(AssistantDailySpend).values(nanodollars=0))
    yield TestClient(app)
    with Session(database_engine()) as db, db.begin():
        db.execute(delete(AssistantTurn))
        db.execute(update(AssistantDailySpend).values(nanodollars=0))


def use(monkeypatch: pytest.MonkeyPatch, server: Server) -> Server:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "mock-key")
    monkeypatch.setattr(assistant_ai, "provider", server.connect)
    return server


def explain(
    client: TestClient,
    slug: str = "trek-fx-2-gen-4",
    items: list[str] | None = None,
    locale: str = "vi",
) -> Response:
    return client.post(
        f"/api/bench/{slug}/explanation",
        headers=headers,
        json={"items": items or [], "locale": locale},
    )


def last_turn() -> tuple[str, str | None, int]:
    with Session(database_engine()) as db:
        turn = db.scalars(
            select(AssistantTurn).order_by(AssistantTurn.at.desc())
        ).first()
        assert turn is not None and turn.tools == ["explain_build"]
        return turn.mode, turn.reason, turn.nanodollars


def spent() -> int:
    with Session(database_engine()) as db:
        return sum(db.scalars(select(AssistantDailySpend.nanodollars)))


@requires_db
def test_known_build_uses_model_and_records_budget(
    bench_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    probe = explain(bench_client, "trek-fx-2-gen-4", ["jett-alloy-rear-rack"])
    assert probe.status_code == 200, probe.text
    summary = probe.json()["summary"]
    assert summary["total_weight_grams"] == 12_490
    assert summary["weight_approximate"] is True
    assert summary["bike_weight_note"] is None
    assert summary["fit_status"] == "check_at_store"
    assert (
        summary["total_price_vnd"]
        == summary["bike_price_vnd"] + summary["items"][0]["price_vnd"]
    )
    total_vi = f"{summary['total_price_vnd']:,}".replace(",", ".")
    server = use(
        monkeypatch,
        Server(
            [
                [
                    (
                        f"Tổng giá bộ Trek FX 2 Gen 4 và Jett Alloy Rear Rack là {total_vi} ₫. "
                        "Tổng cân nặng khoảng 12,49 kg theo số liệu tham khảo của hãng. "
                        "Baga hợp theo thông số và cửa hàng sẽ kiểm tra khi lắp."
                    )
                ]
            ]
        ),
    )
    response = explain(bench_client, "trek-fx-2-gen-4", ["jett-alloy-rear-rack"])
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["source"] == "model"
    assert body["answered"] is True
    assert body["summary"]["total_weight_grams"] == 12_490
    assert response.headers["cache-control"] == "no-store"
    assert "set-cookie" not in response.headers
    assert len(server.requests) == 1
    assert last_turn()[0] == "model"
    assert 0 < spent() < assistant_ai.MAX_ROUND_COST


@requires_db
def test_missing_and_unresolved_weights_report_unknown(
    bench_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    escape = explain(
        bench_client, "giant-escape-disc-2", ["giant-escape-fender-set"], "vi"
    )
    assert escape.status_code == 200, escape.text
    escape_body = escape.json()
    assert escape_body["source"] == "fallback"
    assert escape_body["answered"] is False
    assert escape_body["summary"]["total_weight_grams"] is None
    assert "Giant Escape Disc 2" in escape_body["summary"]["missing_weight_items"]
    assert "Giant Escape Fender Set" in escape_body["summary"]["missing_weight_items"]
    assert "chưa biết" in escape_body["text"].lower()

    brompton = explain(bench_client, "brompton-c-line-4-speed", [], "en")
    assert brompton.status_code == 200, brompton.text
    brompton_body = brompton.json()
    assert brompton_body["summary"]["bike_weight_grams"] is None
    assert brompton_body["summary"]["total_weight_grams"] is None
    assert brompton_body["summary"]["bike_weight_note"] == "from 11.3 kg"
    assert "unknown" in brompton_body["text"].lower()


@requires_db
def test_ungrounded_model_reply_falls_back_to_shop_summary(
    bench_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    use(monkeypatch, Server([["Xe nặng 9.5 kg và giá 10.000.000 ₫."]]))
    response = explain(bench_client, "trek-fx-2-gen-4", ["jett-alloy-rear-rack"])
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["source"] == "fallback"
    assert body["answered"] is False
    assert "12,49 kg" in body["text"]
    assert last_turn()[:2] == ("fallback", "ungrounded")


@requires_db
def test_resilience_on_provider_budget_and_db_failures(
    bench_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert explain(bench_client).json()["source"] == "fallback"
    assert last_turn() == ("fallback", "no_model", 0)

    use(monkeypatch, Server([["ok"]], status=529))
    assert explain(bench_client).json()["source"] == "fallback"
    most = assistant_ai.MAX_ROUND_COST
    assert last_turn() == ("fallback", "unavailable", most)

    monkeypatch.setattr(bench_advice, "DEADLINE", 0.05)
    use(monkeypatch, Server([["ok"]], delay=1))
    assert explain(bench_client).json()["source"] == "fallback"
    assert last_turn() == ("fallback", "timeout", most)
    assert spent() == 2 * most

    with Session(database_engine()) as db:
        setting = db.get(AssistantSetting, 1)
        assert setting is not None
        before = {
            "enabled": setting.enabled,
            "daily_nanodollars": setting.daily_nanodollars,
        }
    try:
        for change, reason in (
            ({"enabled": False}, "disabled"),
            ({"enabled": True, "daily_nanodollars": 1}, "budget"),
        ):
            with Session(database_engine()) as db, db.begin():
                db.execute(update(AssistantSetting).values(**change))
            assert explain(bench_client).json()["source"] == "fallback"
            assert last_turn() == ("fallback", reason, 0)
    finally:
        with Session(database_engine()) as db, db.begin():
            db.execute(update(AssistantSetting).values(**before))

    def broken(*_: object) -> None:
        raise SQLAlchemyError

    with monkeypatch.context() as patch:
        patch.setattr(bench_advice, "reserve", broken)
        assert explain(bench_client).json()["source"] == "fallback"
    assert last_turn() == ("fallback", "unavailable", 0)


@requires_db
def test_validation_origin_and_rate_limit(
    bench_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert explain(bench_client, "no-such-bike").status_code == 404
    assert (
        explain(bench_client, "trek-fx-2-gen-4", ["shimano-pd-r550"]).status_code == 422
    )
    assert (
        bench_client.post(
            "/api/bench/trek-fx-2-gen-4/explanation",
            headers=headers,
            json={"items": [], "locale": "vi", "extra": 1},
        ).status_code
        == 422
    )
    assert (
        bench_client.post(
            "/api/bench/trek-fx-2-gen-4/explanation",
            json={"items": [], "locale": "vi"},
        ).status_code
        == 403
    )
    monkeypatch.setenv("TORI_CHAT_PER_MINUTE", "1")
    with Session(database_engine()) as db, db.begin():
        db.execute(delete(LoginLimit))
    statuses = [explain(bench_client).status_code for _ in range(3)]
    assert statuses[0] == 200 and 429 in statuses
