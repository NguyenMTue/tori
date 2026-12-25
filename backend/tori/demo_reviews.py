"""The sample reviews that `python -m tori.demo --activity` adds.

Each belongs to a demo customer who received the item, and carries the sample mark, so
the shop labels it and leaves it out of every rating. The words stay mild and speak of
fit, comfort, weight, pickup and service only: these are real brands.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from random import Random

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from tori.demo_activity import customer_email, demo_order
from tori.demo_history import History, Plan
from tori.demo_life import scaled_count
from tori.models import (
    OrderHistory,
    OrderLine,
    Product,
    Review,
    Shipment,
    User,
    Variant,
)
from tori.reviews import received_lines

gear_reviews = 55
gear_products = 14
worn = ("helmet", "gloves", "shoes", "jersey", "bib-shorts", "socks")
bike_words = (
    "Cỡ khung cửa hàng tư vấn vừa với mình, ngồi thấy thoải mái.",
    "Tư thế ngồi hơi chồm so với mình, chỉnh lại yên thì ổn.",
    "Yên hơi cứng lúc đầu, đi vài buổi thì quen.",
    "Xe dắt lên cầu thang hơi nặng với mình, còn lại thấy ổn.",
    "Mình đi làm hằng ngày, ngồi dễ chịu.",
    "Tay lái vừa tầm, mình không phải với.",
    "Màu ngoài đời gần giống ảnh. Mình thấy vừa ý.",
    "Mình đi dạo cuối tuần, thấy khá thoải mái.",
    "Lúc đầu phân vân giữa hai cỡ, ngồi thử rồi mới chọn được.",
)
kids_words = (
    "Mua cho bé nhà mình, cỡ vừa với bé.",
    "Bé thấy thoải mái, chỉ cần chỉnh lại một chút là vừa.",
    "Hơi rộng với bé lúc này, chắc vài tháng nữa là vừa.",
    "Bé tự cầm được, không kêu nặng.",
)
worn_words = (
    "Đúng cỡ mình hay chọn, dùng thấy thoải mái.",
    "Hơi ôm với mình, ai thích rộng nên thử trước.",
    "Vừa người, dùng cả buổi vẫn dễ chịu.",
    "Cỡ hơi rộng với mình một chút nhưng vẫn dùng được.",
    "Thấy nhẹ, không bị vướng.",
)
item_words = (
    "Kích thước vừa với nhu cầu của mình.",
    "Cầm hơi nặng tay một chút, còn lại thấy ổn.",
    "Dùng vài hôm thấy ổn, đúng thứ mình cần.",
    "Màu và kích thước giống mô tả trên trang.",
    "Mình cần thêm chút thời gian để quen, nhìn chung là ổn.",
    "Trọng lượng vừa phải với mình.",
)
pickup_words = (
    "Nhận tại cửa hàng nhanh, nhân viên nói chuyện nhẹ nhàng.",
    "Hẹn giờ nào đến nhận đúng giờ đó.",
    "Lúc đến nhận phải chờ một lát vì hơi đông.",
    "Nhân viên giải thích kỹ trước khi mình nhận.",
    "Nhận hàng ở quầy đơn giản.",
)
delivery_words = (
    "Hàng gói gọn gàng, người giao gọi trước khi tới.",
    "Giao tới nhà, nhận và trả tiền mặt đơn giản.",
    "Cửa hàng trả lời câu hỏi của mình lịch sự.",
    "Đặt trên trang dễ, nhận hàng không gặp vấn đề gì.",
)


@dataclass
class SampleReview:
    plan: Plan
    sku: str
    slug: str
    rating: int
    body: str
    days: int
    share: float


def plan_reviews(
    engine: Engine, history: History, seed: int, orders: int
) -> list[SampleReview]:
    """Who reviews what, the same on each run: one for each bike that was collected,
    the rest on the gear that sold most often."""
    # Its own numbers, so that the history itself stays as it was.
    rng = Random(f"reviews-{seed}")
    with Session(engine) as db:
        goods = {
            sku: (slug, kind, category)
            for sku, slug, kind, category in db.execute(
                select(Variant.sku, Product.slug, Product.kind, Product.category).join(
                    Product, Product.id == Variant.product_id
                )
            )
        }
    received = [
        plan
        for plan in history.orders
        if plan.outcome in ("collect", "deliver", "missed")
    ]
    chosen: list[tuple[Plan, str]] = []
    # Each customer speaks of an item once, however often they bought it.
    gear: dict[str, dict[int, tuple[Plan, str]]] = {}
    for plan in received:
        for sku in plan.basket:
            slug, kind, _ = goods[sku]
            if kind == "bike":
                chosen.append((plan, sku))
            else:
                gear.setdefault(slug, {}).setdefault(plan.customer, (plan, sku))
    popular = sorted(gear, key=lambda slug: (-len(gear[slug]), slug))[:gear_products]
    pool = [bought for slug in popular for bought in gear[slug].values()]
    chosen += rng.sample(pool, min(scaled_count(gear_reviews, orders), len(pool)))

    planned: list[SampleReview] = []
    used: set[tuple[str, str]] = set()
    for plan, sku in chosen:
        slug, kind, category = goods[sku]
        words = (
            kids_words
            if category == "kids"
            else bike_words
            if kind == "bike"
            else worn_words
            if kind == "helmet" or category in worn
            else item_words
        )
        service = delivery_words if plan.method == "cash_delivery" else pickup_words
        fresh = [text for text in words if (slug, text) not in used] or list(words)
        opinion = rng.choice(fresh)
        used.add((slug, opinion))
        body = f"{opinion} {rng.choice(service)}" if rng.random() < 0.7 else opinion
        planned.append(
            SampleReview(
                plan,
                sku,
                slug,
                rng.choices((3, 4, 5), (2, 5, 3))[0],
                body,
                rng.randint(3, 30),
                rng.uniform(0.2, 0.9),
            )
        )
    return planned


def add_reviews(engine: Engine, planned: list[SampleReview], end: datetime) -> int:
    """How many were added; a review that is already there, shown or hidden, stays."""
    added = 0
    for item in planned:
        email = customer_email(item.plan.customer)
        with Session(engine) as db, db.begin():
            order = db.scalar(demo_order(item.plan.key, email))
            author = db.scalar(select(User.id).where(User.email == email))
            if order is None or author is None:
                continue
            # The same rule as for a real buyer: only what was received.
            line = db.scalar(
                received_lines(item.slug, author)
                .where(OrderLine.order_id == order.id, OrderLine.sku == item.sku)
                .limit(1)
            )
            if line is None:
                continue
            at = db.scalar(
                select(func.max(Shipment.delivered_at)).where(
                    Shipment.order_id == order.id
                )
            ) or db.scalar(
                select(func.max(OrderHistory.recorded_at)).where(
                    OrderHistory.order_id == order.id,
                    OrderHistory.operation == "collect",
                )
            )
            assert at is not None, item.plan.key
            room = max(end - at, timedelta())
            saved = db.scalar(
                insert(Review)
                .values(
                    line_id=line.id,
                    author_id=author,
                    rating=item.rating,
                    body=item.body,
                    display_name=f"Khách mẫu {item.plan.customer:02}",
                    sample=True,
                    created_at=at + min(timedelta(days=item.days), room * item.share),
                )
                .on_conflict_do_nothing(
                    index_elements=[Review.line_id, Review.author_id]
                )
                .returning(Review.id)
            )
            added += saved is not None
    return added
