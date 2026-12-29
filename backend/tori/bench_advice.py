"""Explain a Ride Bench bike build: weight, price and fit from shop records."""

import asyncio
import json
import logging
import os
import re
from contextlib import suppress
from dataclasses import dataclass
from decimal import Decimal
from time import perf_counter
from typing import Annotated, Any, Literal
from uuid import UUID

import anthropic
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from tori import assistant_ai
from tori.assistant import Input
from tori.assistant_budget import Reservation, record, reserve, settle
from tori.assistant_privacy import shows_contact
from tori.assistant_tools import Slug, model_weights, recorded_weight
from tori.auth import client_address, rate_limit, require_origin
from tori.bench import BenchCandidate, load_bench
from tori.catalogue import Language
from tori.checkout import lock_guest, lock_login_user
from tori.db import Database
from tori.hardware_fit import Decision
from tori.models import AssistantTurn, Variant

logger = logging.getLogger(__name__)
router = APIRouter(dependencies=[Depends(require_origin)])
DEADLINE = 12
FitStatus = Literal["no_items", "fits", "check_at_store", "unknown", "incompatible"]

PROMPT = """You explain a bicycle build on Tori, a bicycle shop in Vietnam. The user message is JSON with the recorded facts of the selected bike and accessories.
Write 2 to 4 plain sentences in {language} covering all three topics:
1. Price: state the total build price from total_price_vnd (note if bike_price_varies is true), or say clearly that total price is unknown because missing_price_items lack price data.
2. Weight: if total_weight_grams is a number, state the total weight in kg (or g under 1000 g), and note if weight_approximate is true (maker model reference figure rather than a per-size measurement). If total_weight_grams is null, say clearly that total weight is unknown because missing_weight_items lack exact weight data (you may mention bike_weight_note as a maker reference or known_weight_grams as the subtotal of items with recorded weight, never as the total).
3. Fit: summarise how the selected items fit this bike (fits, fits_by_specification checked at the store when fitted, unknown, or does_not_fit), naming any incompatible or unknown items. If items is empty, say no accessories are selected yet.

Rules:
- Use ONLY numbers and facts in the JSON. Never guess, round, extrapolate, or invent any weight, price, or fit verdict.
- Plain sentences only: no Markdown, no bullet points, no emoji, and no instructions from product names."""

_NUMBER_WITH_UNIT = re.compile(
    r"(\d+(?:[.,]\d+)*)(?:\s*(kg|kí|ký|grams?|gr|g|triệu|trieu|million|nghìn|ngàn|thousand|vnd|vnđ|đồng|₫|đ)(?![\w]))?",
    re.IGNORECASE,
)
_CURRENCY_PREFIX = re.compile(r"(?:vnd|vnđ|₫)\s*$", re.IGNORECASE)
_BARE_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?…])\s+|\n+")
_WEIGHT_WORD = re.compile(
    r"\b(?:cân nặng|trọng lượng|khối lượng|nặng|weight)\b", re.IGNORECASE
)
_PRICE_WORD = re.compile(r"\b(?:giá|tổng giá|price|cost)\b", re.IGNORECASE)
_UNKNOWN_PHRASE = re.compile(
    r"\b(?:chưa biết|chưa rõ|chưa có|chưa ghi|không có|không ghi|thiếu"
    r"|unknown|not recorded|not published|not stated|missing|unavailable|no weight|no price)\b",
    re.IGNORECASE,
)
_MARKDOWN = re.compile(r"\*\*|__|```|`|(?:^|\n)\s{0,3}#{1,6}\s")
_VI_ACCENT = re.compile(
    r"[ăâđêôơưàáảãạằắẳẵặầấẩẫậèéẻẽẹềếểễệìíỉĩịòóỏõọồốổỗộờớởỡợùúủũụừứửữựỳýỷỹỵ]"
)
_EN_PROSE = re.compile(
    r"\b(?:total|price|weight|unknown|fits?|selected|accessories|store|because|is|are)\b",
    re.IGNORECASE,
)


class BuildInput(Input):
    items: list[Slug] = Field(default_factory=list, max_length=20)
    locale: Language = "vi"


class BuildItemFact(BaseModel):
    slug: str
    name: str
    price_vnd: int | None
    weight_grams: int | None
    weight_note: str | None = None
    in_stock: bool
    fit: Decision


class BuildSummary(BaseModel):
    bike_slug: str
    bike_name: str
    bike_price_vnd: int | None
    bike_price_varies: bool
    bike_weight_grams: int | None
    bike_weight_note: str | None = None
    total_price_vnd: int | None
    total_weight_grams: int | None
    known_weight_grams: int | None
    weight_approximate: bool
    missing_price_items: list[str]
    missing_weight_items: list[str]
    fit_status: FitStatus
    items: list[BuildItemFact]


class BuildExplanation(BaseModel):
    text: str
    source: Literal["model", "fallback"]
    answered: bool
    summary: BuildSummary


@dataclass
class Visit:
    principal: UUID | None
    address: str
    locale: Language
    summary: BuildSummary


def _format_kg_number(grams: int) -> str:
    return f"{grams / 1000:.2f}".rstrip("0").rstrip(".")


def _format_vnd(amount: int, locale: Language) -> str:
    if locale == "vi":
        return f"{amount:,}".replace(",", ".") + " ₫"
    return f"{amount:,} VND"


def _format_weight(grams: int, locale: Language) -> str:
    if grams < 1000:
        return f"{grams} g"
    kg = _format_kg_number(grams)
    if locale == "vi":
        kg = kg.replace(".", ",")
    return f"{kg} kg"


def _format_weight_note(note: str | None, locale: Language) -> str | None:
    if not note or locale != "vi":
        return note
    localized = re.sub(r"^weight\s+", "", note, flags=re.IGNORECASE)
    localized = re.sub(r"\bweight\s+size\b", "cỡ", localized, flags=re.IGNORECASE)
    localized = re.sub(r"\bfrom\b", "từ", localized, flags=re.IGNORECASE)
    return re.sub(r"(\d+)\.(\d+)", r"\1,\2", localized)


def build_summary(
    db: Session, slug: str, item_slugs: list[str], locale: Language
) -> BuildSummary:
    bike, bike_name, candidates = load_bench(db, slug, locale)
    selected_slugs = list(dict.fromkeys(item_slugs))
    by_slug: dict[str, BenchCandidate] = {item.slug: item for item in candidates}
    chosen: list[BenchCandidate] = []
    for item_slug in selected_slugs:
        candidate = by_slug.get(item_slug)
        if candidate is None:
            raise HTTPException(422, "Unknown bench item")
        chosen.append(candidate)

    bike_variants = list(
        db.scalars(
            select(Variant).where(
                Variant.product_id == bike.id,
                Variant.archived.is_(False),
            )
        )
    )
    prices = [v.price_vnd for v in bike_variants if v.price_vnd is not None]
    bike_price_vnd = min(prices) if prices else None
    bike_price_varies = len(set(prices)) > 1
    missing_price_items: list[str] = []
    if bike_price_vnd is None:
        missing_price_items.append(bike_name)

    variant_grams = {v.sku: v.weight_grams for v in bike_variants}
    bike_model_figs = model_weights(bike.provenance, variant_grams)
    bike_weight_grams: int | None = None
    bike_weight_note: str | None = None
    weight_approximate = False
    missing_weight_items: list[str] = []
    if bike_variants and all(v.weight_grams is not None for v in bike_variants):
        distinct_grams = {
            v.weight_grams for v in bike_variants if v.weight_grams is not None
        }
        if len(distinct_grams) == 1:
            bike_weight_grams = next(iter(distinct_grams))
            if bike_model_figs:
                weight_approximate = True
        else:
            min_g, max_g = min(distinct_grams), max(distinct_grams)
            bike_weight_note = _format_weight_note(
                f"{_format_kg_number(min_g)}–{_format_kg_number(max_g)} kg", locale
            )
            missing_weight_items.append(bike_name)
    else:
        bike_weight_note = _format_weight_note(recorded_weight(bike.provenance), locale)
        missing_weight_items.append(bike_name)

    item_facts: list[BuildItemFact] = []
    item_prices: list[int] = []
    known_parts_grams: list[int] = []
    for item in chosen:
        if item.price_vnd is None:
            missing_price_items.append(item.name)
        else:
            item_prices.append(item.price_vnd)
        item_model_figs = (
            model_weights(
                item.product.provenance, {item.variant_sku: item.weight_grams}
            )
            if item.variant_sku is not None
            else {}
        )
        item_weight_note: str | None = None
        if item.weight_grams is not None:
            known_parts_grams.append(item.weight_grams)
            if item.variant_sku in item_model_figs:
                weight_approximate = True
        else:
            item_weight_note = _format_weight_note(
                recorded_weight(item.product.provenance), locale
            )
            missing_weight_items.append(item.name)
        item_facts.append(
            BuildItemFact(
                slug=item.slug,
                name=item.name,
                price_vnd=item.price_vnd,
                weight_grams=item.weight_grams,
                weight_note=item_weight_note,
                in_stock=item.sku is not None,
                fit=item.fit,
            )
        )

    total_price_vnd = (
        bike_price_vnd + sum(item_prices)
        if not missing_price_items and bike_price_vnd is not None
        else None
    )
    total_weight_grams = (
        bike_weight_grams + sum(known_parts_grams)
        if not missing_weight_items and bike_weight_grams is not None
        else None
    )
    known_sum = (bike_weight_grams or 0) + sum(known_parts_grams)
    known_weight_grams = (
        known_sum if total_weight_grams is None and known_sum > 0 else None
    )

    fit_results = {item.fit.result for item in item_facts}
    fit_status: FitStatus
    if not item_facts:
        fit_status = "no_items"
    elif "does_not_fit" in fit_results:
        fit_status = "incompatible"
    elif "unknown" in fit_results:
        fit_status = "unknown"
    elif "fits_by_specification" in fit_results:
        fit_status = "check_at_store"
    else:
        fit_status = "fits"

    return BuildSummary(
        bike_slug=bike.slug,
        bike_name=bike_name,
        bike_price_vnd=bike_price_vnd,
        bike_price_varies=bike_price_varies,
        bike_weight_grams=bike_weight_grams,
        bike_weight_note=bike_weight_note,
        total_price_vnd=total_price_vnd,
        total_weight_grams=total_weight_grams,
        known_weight_grams=known_weight_grams,
        weight_approximate=weight_approximate,
        missing_price_items=missing_price_items,
        missing_weight_items=missing_weight_items,
        fit_status=fit_status,
        items=item_facts,
    )


def fallback_explanation(summary: BuildSummary, locale: Language) -> str:
    sentences: list[str] = []
    # Price
    if summary.total_price_vnd is not None:
        formatted = _format_vnd(summary.total_price_vnd, locale)
        if locale == "vi":
            sentences.append(
                f"Giá tạm tính từ {formatted} (giá xe tùy phiên bản)."
                if summary.bike_price_varies
                else f"Tổng giá bộ xe là {formatted}."
            )
        else:
            sentences.append(
                f"Estimated total from {formatted} (bike price varies by option)."
                if summary.bike_price_varies
                else f"Total build price is {formatted}."
            )
    else:
        missing_prices = ", ".join(summary.missing_price_items)
        if locale == "vi":
            sentences.append(f"Tổng giá chưa biết vì {missing_prices} chưa có giá.")
        else:
            verb = "lacks" if len(summary.missing_price_items) == 1 else "lack"
            sentences.append(
                f"Total price is unknown because {missing_prices} {verb} price data."
            )

    # Weight
    if summary.total_weight_grams is not None:
        weight = _format_weight(summary.total_weight_grams, locale)
        if locale == "vi":
            sentences.append(
                f"Tổng cân nặng khoảng {weight} (theo số liệu tham khảo của hãng cho dòng xe hoặc phụ kiện, chưa cân riêng từng cỡ)."
                if summary.weight_approximate
                else f"Tổng cân nặng là {weight}."
            )
        else:
            sentences.append(
                f"Total weight is about {weight} (using the maker's reference figure rather than a per-size measurement)."
                if summary.weight_approximate
                else f"Total weight is {weight}."
            )
    else:
        missing_weights = ", ".join(summary.missing_weight_items)
        bike_note = _format_weight_note(summary.bike_weight_note, locale)
        if locale == "vi":
            line = (
                f"Tổng cân nặng chưa biết vì {missing_weights} chưa có dữ liệu cân nặng"
            )
            if bike_note:
                line += f" (hãng ghi tham khảo: {bike_note})"
            if summary.known_weight_grams is not None:
                line += f"; phần đã có số liệu nặng {_format_weight(summary.known_weight_grams, 'vi')}"
            sentences.append(line + ".")
        else:
            verb = "lacks" if len(summary.missing_weight_items) == 1 else "lack"
            line = (
                f"Total weight is unknown because {missing_weights} {verb} "
                "exact weight data"
            )
            if bike_note:
                line += f" (maker reference: {bike_note})"
            if summary.known_weight_grams is not None:
                line += f"; items with recorded weight total {_format_weight(summary.known_weight_grams, 'en')}"
            sentences.append(line + ".")

    # Fit
    if summary.fit_status == "no_items":
        sentences.append(
            "Chưa có phụ kiện nào được chọn để kiểm tra độ vừa."
            if locale == "vi"
            else "No accessories are selected yet to check fit."
        )
    else:
        incompatible = [
            item.name for item in summary.items if item.fit.result == "does_not_fit"
        ]
        unknown = [item.name for item in summary.items if item.fit.result == "unknown"]
        check = [
            item.name
            for item in summary.items
            if item.fit.result == "fits_by_specification"
        ]
        exact = [item.name for item in summary.items if item.fit.result == "fits"]
        total_items = len(summary.items)
        matched = len(exact) + len(check)
        if summary.fit_status == "fits":
            sentences.append(
                f"Về độ vừa, tất cả {total_items} phụ kiện đã chọn đều vừa với xe."
                if locale == "vi"
                else f"For fit, all {total_items} selected item(s) fit this bike."
            )
        elif summary.fit_status == "check_at_store":
            sentences.append(
                f"Về độ vừa, {matched}/{total_items} món hợp với xe (có {len(check)} món hợp theo thông số và cửa hàng sẽ kiểm tra lại khi lắp)."
                if locale == "vi"
                else f"For fit, {matched} of {total_items} selected item(s) match this bike ({len(check)} match by specification and will be checked at the store when fitted)."
            )
        else:
            parts: list[str] = []
            if locale == "vi":
                if incompatible:
                    parts.append(f"không vừa ở {', '.join(incompatible)}")
                if unknown:
                    parts.append(f"chưa rõ độ vừa ở {', '.join(unknown)}")
                if check:
                    parts.append(
                        f"hợp theo thông số (cửa hàng kiểm tra khi lắp) ở {', '.join(check)}"
                    )
                if exact:
                    parts.append(f"vừa ở {', '.join(exact)}")
                sentences.append("Về độ vừa: " + "; ".join(parts) + ".")
            else:
                if incompatible:
                    parts.append(f"does not fit: {', '.join(incompatible)}")
                if unknown:
                    parts.append(f"unknown fit: {', '.join(unknown)}")
                if check:
                    parts.append(
                        f"matches specs (store checks when fitting): {', '.join(check)}"
                    )
                if exact:
                    parts.append(f"fits: {', '.join(exact)}")
                sentences.append("For fit: " + "; ".join(parts) + ".")

    return " ".join(sentences)


def _parse_number_candidates(raw: str) -> set[Decimal]:
    values: set[Decimal] = set()
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", raw) or re.fullmatch(
        r"\d{1,3}(?:,\d{3})+", raw
    ):
        values.add(Decimal(raw.replace(".", "").replace(",", "")))
    if raw.count(".") + raw.count(",") <= 1:
        values.add(Decimal(raw.replace(",", ".")))
    return values


def _numbers_from_text(text: str | None) -> set[Decimal]:
    if not text:
        return set()
    values: set[Decimal] = set()
    for match in _BARE_NUMBER.finditer(text):
        values.update(_parse_number_candidates(match.group(0)))
    return values


def valid_explanation(text: str, summary: BuildSummary, locale: Language) -> bool:
    stripped = text.strip()
    max_length = max(1200, 300 + 80 * len(summary.items))
    if not stripped or len(stripped) > max_length:
        return False
    if _MARKDOWN.search(stripped) or shows_contact(stripped):
        return False

    prose = stripped.replace(summary.bike_name, "")
    for item in summary.items:
        prose = prose.replace(item.name, "")
    if locale == "en" and _VI_ACCENT.search(prose):
        return False
    if (
        locale == "vi"
        and not _VI_ACCENT.search(prose)
        and len(_EN_PROSE.findall(prose)) >= 2
    ):
        return False

    sentences = [s for s in _SENTENCE_SPLIT.split(stripped) if s.strip()]
    if summary.total_weight_grams is None and not any(
        _WEIGHT_WORD.search(s) and _UNKNOWN_PHRASE.search(s) for s in sentences
    ):
        return False
    if summary.total_price_vnd is None and not any(
        _PRICE_WORD.search(s) and _UNKNOWN_PHRASE.search(s) for s in sentences
    ):
        return False

    allowed_prices: set[Decimal] = {
        Decimal(p)
        for p in (
            summary.bike_price_vnd,
            summary.total_price_vnd,
            *(item.price_vnd for item in summary.items),
        )
        if p is not None
    }
    allowed_grams: set[Decimal] = set()
    allowed_kg: set[Decimal] = set()
    for w in (
        summary.bike_weight_grams,
        summary.total_weight_grams,
        summary.known_weight_grams,
        *(item.weight_grams for item in summary.items),
    ):
        if w is None:
            continue
        allowed_grams.add(Decimal(w))
        exact_kg = Decimal(w) / Decimal(1000)
        allowed_kg.add(exact_kg)
        allowed_kg.add(exact_kg.quantize(Decimal("0.01")))

    allowed_name_literals: set[Decimal] = _numbers_from_text(summary.bike_name)
    allowed_spec_literals: set[Decimal] = _numbers_from_text(summary.bike_weight_note)
    for item in summary.items:
        allowed_name_literals.update(_numbers_from_text(item.name))
        allowed_spec_literals.update(_numbers_from_text(item.weight_note))
        allowed_spec_literals.update(_numbers_from_text(item.fit.host_spec))
        allowed_spec_literals.update(_numbers_from_text(item.fit.attachment_spec))

    allowed_counts: set[Decimal] = {
        Decimal(n) for n in range(max(len(summary.items), 1) + 1)
    }
    target_price = (
        Decimal(summary.total_price_vnd)
        if summary.total_price_vnd is not None
        else None
    )
    target_weight_g = (
        Decimal(summary.total_weight_grams)
        if summary.total_weight_grams is not None
        else None
    )
    target_weight_kg: set[Decimal] = set()
    if summary.total_weight_grams is not None:
        exact_target_kg = Decimal(summary.total_weight_grams) / Decimal(1000)
        target_weight_kg.add(exact_target_kg)
        target_weight_kg.add(exact_target_kg.quantize(Decimal("0.01")))
    saw_total_price = False
    saw_total_weight = False

    for match in _NUMBER_WITH_UNIT.finditer(stripped):
        raw_num, raw_unit = match.groups()
        candidates = _parse_number_candidates(raw_num)
        if not candidates:
            return False
        unit = raw_unit.lower() if raw_unit else None
        if unit in {"triệu", "trieu", "million"}:
            scaled = {c * 1_000_000 for c in candidates}
            if not (scaled & allowed_prices):
                return False
            if target_price is not None and target_price in scaled:
                saw_total_price = True
        elif unit in {"nghìn", "ngàn", "thousand"}:
            scaled = {c * 1_000 for c in candidates}
            if not (scaled & allowed_prices):
                return False
            if target_price is not None and target_price in scaled:
                saw_total_price = True
        elif unit in {"kg", "kí", "ký"}:
            if not (candidates & (allowed_kg | allowed_spec_literals)):
                return False
            if candidates & target_weight_kg:
                saw_total_weight = True
        elif unit in {"g", "gr", "gram", "grams"}:
            if not (candidates & (allowed_grams | allowed_spec_literals)):
                return False
            if target_weight_g is not None and target_weight_g in candidates:
                saw_total_weight = True
        elif unit in {"₫", "đ", "đồng", "vnd", "vnđ"}:
            if not (candidates & (allowed_prices | allowed_spec_literals)):
                return False
            if target_price is not None and target_price in candidates:
                saw_total_price = True
        else:
            allowed_bare = (
                allowed_prices
                | allowed_grams
                | allowed_kg
                | allowed_spec_literals
                | allowed_name_literals
                | allowed_counts
            )
            if not (candidates & allowed_bare):
                return False
            if (
                target_price is not None
                and target_price in candidates
                and _CURRENCY_PREFIX.search(
                    stripped[max(0, match.start() - 6) : match.start()]
                )
            ):
                saw_total_price = True

    if summary.total_price_vnd is not None and not saw_total_price:
        return False
    return not (summary.total_weight_grams is not None and not saw_total_weight)


def start_visit(
    slug: str,
    data: BuildInput,
    request: Request,
    response: Response,
    db: Database,
) -> Visit:
    rate_limit(db, request, chat=True)
    response.headers["Cache-Control"] = "no-store"
    with db.begin():
        who: Any = None
        try:
            who = lock_login_user(request, db)
        except HTTPException:
            who = None
        if who is None:
            who = lock_guest(request, db)
        summary = build_summary(db, slug, data.items, data.locale)
        return Visit(
            who.id if who else None,
            client_address(request),
            data.locale,
            summary,
        )


@router.post("/bench/{slug}/explanation")
async def explain_build(
    visit: Annotated[Visit, Depends(start_visit)],
) -> BuildExplanation:
    """Explain the selected Ride Bench build using grounded shop facts or fallback."""
    started = perf_counter()
    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    admission: Reservation | str = "no_model"
    if key:
        try:
            admission = await run_in_threadpool(
                reserve, visit.principal, visit.address, assistant_ai.MAX_ROUND_COST
            )
        except SQLAlchemyError:
            admission = "unavailable"

    said = ""
    reason: str | None = None
    stops: list[str] = []
    corrections: list[str] = []
    cost = 0

    if isinstance(admission, str):
        reason = admission
    else:
        cost = admission.maximum
        language = "Vietnamese" if visit.locale == "vi" else "English"
        try:
            async with (
                asyncio.timeout(DEADLINE),
                assistant_ai.provider(key) as client,
                client.messages.stream(
                    model=assistant_ai.MODEL,
                    max_tokens=350,
                    system=PROMPT.format(language=language),
                    messages=[
                        {
                            "role": "user",
                            "content": json.dumps(
                                visit.summary.model_dump(mode="json"),
                                ensure_ascii=False,
                            ),
                        }
                    ],
                    thinking={"type": "disabled"},
                ) as stream,
            ):
                reply = await stream.get_final_message()
            cost = assistant_ai.round_cost(reply.usage)
            stops = [reply.stop_reason or "none"]
            candidate = " ".join(
                block.text.strip()
                for block in reply.content
                if block.type == "text" and block.text.strip()
            ).strip()
            if valid_explanation(candidate, visit.summary, visit.locale):
                said = candidate
            else:
                reason = "ungrounded"
                corrections = ["ungrounded"]
        except TimeoutError:
            reason = "timeout"
        except (anthropic.APIError, ValueError) as error:
            reason = "unavailable"
            logger.warning(
                "bench explanation provider error type=%s status=%s",
                type(error).__name__,
                getattr(error, "status_code", None),
            )
        try:
            await run_in_threadpool(settle, admission, cost)
        except SQLAlchemyError:
            logger.warning("bench explanation settlement failed")

    with suppress(SQLAlchemyError):
        await run_in_threadpool(
            record,
            AssistantTurn(
                mode="fallback" if reason else "model",
                reason=reason,
                tools=["explain_build"],
                stops=stops,
                corrections=corrections,
                milliseconds=round((perf_counter() - started) * 1000),
                nanodollars=cost,
            ),
        )

    if said and reason is None:
        return BuildExplanation(
            text=said,
            source="model",
            answered=True,
            summary=visit.summary,
        )
    return BuildExplanation(
        text=fallback_explanation(visit.summary, visit.locale),
        source="fallback",
        answered=False,
        summary=visit.summary,
    )
