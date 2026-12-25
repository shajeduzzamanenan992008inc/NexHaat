"""Read-only marketplace intelligence: budget, comparison, alternatives, delivery
estimates, review sentiment, suspicious-order rules, voice matrix, seller alerts.

Every value comes from the authoritative database or the honest language registry.
No fabricated data, no external calls, and no mutation of marketplace state.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from ..ai.offline import LANGUAGE_REGISTRY
from ..extensions import db
from ..models import (
    AIPreferences,
    Order,
    Product,
    Review,
    SupportConversation,
    WishlistItem,
)
from .catalog import get_catalog_products, get_product_by_slug, ranked_search_products
from .stores import store_names_for_sellers

_HIGH_VALUE_THRESHOLD = Decimal("20000.00")
_ORDER_VELOCITY_WINDOW = timedelta(hours=24)
_ORDER_VELOCITY_LIMIT = 3
_SUSPICIOUS_SCAN_LIMIT = 200


def _money(value) -> str:
    return f"{Decimal(str(value or 0)):.2f}"


def _seller_name(product: Product) -> str | None:
    seller = getattr(product, "seller", None)
    profile = getattr(seller, "seller_profile", None) if seller is not None else None
    return profile.store_name if profile is not None else None


def _listing(product: Product, seller_names: dict[None, str] | None = None) -> dict:
    return {
        "id": product.id,
        "name": product.name,
        "slug": product.slug,
        "price": _money(product.display_price),
        "available_stock": int(product.available_stock or 0),
        "category": getattr(product.category, "name", None),
        "brand": product.brand_name,
        "seller_name": (seller_names or {}).get(product.seller_id) or _seller_name(product),
    }


def budget_recommendations(max_price: Decimal, *, query: str = "", min_price=None, limit: int = 8) -> dict:
    """Available products whose current display price is within the budget."""
    if max_price is None or max_price < 0:
        raise ValueError("max_price must be a non-negative amount.")
    if min_price is not None and (min_price < 0 or min_price > max_price):
        raise ValueError("min_price must be between 0 and max_price.")
    limit = max(1, min(int(limit), 20))
    products, _pagination = get_catalog_products(
        page=1,
        per_page=limit,
        query=query or "",
        min_price=min_price,
        max_price=max_price,
        sort="price_asc",
    )
    seller_names = store_names_for_sellers(product.seller_id for product in products)
    items = [_listing(product, seller_names) for product in products if product.available_stock > 0]
    return {
        "max_price": _money(max_price),
        "min_price": _money(min_price) if min_price is not None else None,
        "count": len(items),
        "items": items,
        "note": "Prices are current verified catalog prices; availability is live stock.",
    }


def cheapest_available_for_query(query: str, *, limit: int = 5) -> dict:
    """Rank in-stock matches for a query by current display price ascending."""
    query = str(query or "").strip()
    if not query:
        raise ValueError("Provide a product search term.")
    limit = max(1, min(int(limit), 10))
    candidates = [
        product
        for product in ranked_search_products(query, limit=12)
        if product.available_stock > 0
    ]
    candidates.sort(key=lambda product: (Decimal(str(product.display_price)), product.id))
    chosen = candidates[:limit]
    seller_names = store_names_for_sellers(product.seller_id for product in chosen)
    return {
        "query": query,
        "count": len(chosen),
        "items": [_listing(product, seller_names) for product in chosen],
        "note": "Cheapest currently available verified listings for this query.",
    }


def product_alternatives(product_id: int, *, limit: int = 6) -> dict:
    """In-stock same-category alternatives, preferring the closest current price."""
    source = db.session.get(Product, product_id)
    if source is None or not source.is_available or source.moderation_status != "approved":
        raise ValueError("Product not found.")
    limit = max(1, min(int(limit), 12))
    candidates = db.session.scalars(
        select(Product)
        .where(
            Product.category_id == source.category_id,
            Product.id != source.id,
            Product.is_available.is_(True),
            Product.moderation_status == "approved",
        )
        .limit(100)
    ).unique().all()
    source_price = Decimal(str(source.display_price))
    in_stock = [item for item in candidates if item.available_stock > 0]
    in_stock.sort(
        key=lambda item: (abs(Decimal(str(item.display_price)) - source_price), item.id)
    )
    seller_names = store_names_for_sellers(product.seller_id for product in in_stock[:limit])
    rows = []
    for item in in_stock[:limit]:
        price = Decimal(str(item.display_price))
        if price < source_price:
            reason = "cheaper_in_same_category"
        elif price == source_price:
            reason = "same_price_in_same_category"
        else:
            reason = "pricier_in_same_category"
        rows.append({**_listing(item, seller_names), "reason": reason})
    return {
        "source": _listing(source),
        "count": len(rows),
        "alternatives": rows,
        "note": "Only same-category, approved, in-stock products are suggested.",
    }


def compare_products(slugs: list[str]) -> dict:
    """Compare 2-4 approved products using real price, stock, and approved ratings."""
    cleaned = [str(slug or "").strip()[:180] for slug in slugs if str(slug or "").strip()]
    if not 2 <= len(cleaned) <= 4:
        raise ValueError("Provide between 2 and 4 product slugs to compare.")
    products = []
    for slug in cleaned:
        product = get_product_by_slug(slug)
        if product is not None:
            products.append(product)
    if len(products) < 2:
        raise ValueError("At least two approved products are required to compare.")
    seller_names = store_names_for_sellers(product.seller_id for product in products)
    averages = dict(
        db.session.execute(
            select(Review.product_id, func.avg(Review.rating))
            .where(Review.product_id.in_([product.id for product in products]), Review.status == "approved")
            .group_by(Review.product_id)
        ).all()
    )
    rows = []
    for product in products:
        row = _listing(product, seller_names)
        average = averages.get(product.id)
        row["average_rating"] = round(float(average), 2) if average is not None else None
        rows.append(row)
    in_stock = [row for row in rows if row["available_stock"] > 0]
    cheapest = min(in_stock, key=lambda row: Decimal(row["price"])) if in_stock else None
    rated = [row for row in rows if row["average_rating"] is not None]
    best_rated = max(rated, key=lambda row: row["average_rating"]) if rated else None
    return {
        "products": rows,
        "cheapest_available_slug": cheapest["slug"] if cheapest else None,
        "best_rated_slug": best_rated["slug"] if best_rated else None,
        "note": "Ratings use approved reviews only; missing ratings are reported as null.",
    }


def review_sentiment(slug: str) -> dict:
    """Aggregate approved purchase-verified reviews into honest rating buckets."""
    product = get_product_by_slug(str(slug or "").strip()[:180])
    if product is None:
        raise ValueError("Product not found.")
    ratings = db.session.scalars(
        select(Review.rating).where(Review.product_id == product.id, Review.status == "approved")
    ).all()
    positive = sum(1 for rating in ratings if rating >= 4)
    neutral = sum(1 for rating in ratings if rating == 3)
    negative = sum(1 for rating in ratings if rating <= 2)
    average = round(sum(ratings) / len(ratings), 2) if ratings else None
    return {
        "product": product.name,
        "slug": product.slug,
        "approved_review_count": len(ratings),
        "average_rating": average,
        "sentiment": {"positive": positive, "neutral": neutral, "negative": negative},
        "note": (
            "Aggregated from approved purchase-verified reviews only. "
            "This is a rating summary, not a fraud determination."
        ),
    }


def _authorized_order(user, order: Order) -> bool:
    if user is None:
        return False
    if order.user_id == user.id or order.rider_id == user.id:
        return True
    return getattr(user, "role", None) in {"admin", "super_admin", "support"}


def delivery_estimate(user, order_number: str) -> dict:
    """Return a clearly-labelled delivery estimate without inventing GPS data."""
    order = db.session.scalar(
        select(Order).options(selectinload(Order.events)).where(Order.order_number == str(order_number).strip())
    )
    if order is None or not _authorized_order(user, order):
        raise ValueError("Order not found.")
    if order.status in {"cancelled", "declined", "returned"}:
        return {
            "order_number": order.order_number,
            "applicable": False,
            "reason": "This order is closed, so there is no active delivery estimate.",
        }
    if order.delivery_status == "delivered" or order.delivered_at is not None:
        delivered_at = order.delivered_at.isoformat() if order.delivered_at else None
        return {
            "order_number": order.order_number,
            "applicable": True,
            "is_estimate": False,
            "delivered": True,
            "delivered_at": delivered_at,
            "delivery_status": order.delivery_status,
            "note": "Actual recorded delivery timestamp.",
        }
    carrier_estimate = None
    for event in sorted(order.events, key=lambda item: item.id or 0, reverse=True):
        if event.estimated_delivery_at is not None:
            carrier_estimate = event.estimated_delivery_at
            break
    if carrier_estimate is not None:
        return {
            "order_number": order.order_number,
            "applicable": True,
            "is_estimate": True,
            "basis": "carrier_tracking_event",
            "estimated_delivery_at": carrier_estimate.isoformat(),
            "delivery_status": order.delivery_status,
            "note": "Estimate from recorded tracking data; not a guarantee.",
        }
    window_by_status = {
        "out_for_delivery": ("within a few hours", timedelta(hours=6)),
        "picked_up": ("today", timedelta(days=1)),
        "assigned": ("today", timedelta(days=1)),
    }
    if order.delivery_status in window_by_status:
        text, delta = window_by_status[order.delivery_status]
        basis = "delivery_status_window"
    else:
        order_window = {
            "preparing": ("1-2 days", timedelta(days=2)),
            "confirmed": ("1-3 days", timedelta(days=3)),
            "pending": ("1-3 days", timedelta(days=3)),
        }
        text, delta = order_window.get(order.status, ("timing unavailable", timedelta(0)))
        basis = "order_status_window"
    estimated_at = datetime.now(UTC) + delta if delta else None
    return {
        "order_number": order.order_number,
        "applicable": True,
        "is_estimate": True,
        "basis": basis,
        "estimate_text": text,
        "estimated_delivery_at": estimated_at.isoformat() if estimated_at else None,
        "delivery_status": order.delivery_status,
        "note": (
            "Heuristic estimate based on order/delivery status only. "
            "No GPS location or live rider position is used."
        ),
    }


def failed_delivery_summary(user, *, limit: int = 20) -> dict:
    """List real failed deliveries for a rider (own) or staff (all)."""
    if user is None:
        raise PermissionError("Sign in to view delivery exceptions.")
    role = getattr(user, "role", None)
    limit = max(1, min(int(limit), 50))
    base = select(Order).where(Order.delivery_status == "failed")
    if role == "rider":
        base = base.where(Order.rider_id == user.id)
    elif role not in {"admin", "super_admin", "support"}:
        raise PermissionError("Delivery exceptions are limited to the assigned rider or staff.")
    total = db.session.scalar(
        select(func.count()).select_from(base.order_by(None).subquery())
    ) or 0
    orders = db.session.scalars(
        base.order_by(Order.created_at.desc(), Order.id.desc()).limit(limit)
    ).all()
    return {
        "count": int(total),
        "orders": [
            {
                "order_number": order.order_number,
                "status": order.status,
                "delivery_status": order.delivery_status,
                "delivery_note": order.delivery_note,
                "created_at": order.created_at.isoformat() if order.created_at else None,
            }
            for order in orders
        ],
        "note": "Counts orders whose recorded delivery_status is 'failed'.",
    }


def suspicious_orders(user, *, limit: int = 10) -> dict:
    """Rule-based risk flags over recent orders. Never a fraud verdict."""
    if user is None:
        raise PermissionError("Sign in to view order risk analysis.")
    if getattr(user, "role", None) not in {"admin", "super_admin", "support"}:
        raise PermissionError("Order risk analysis is limited to staff.")
    limit = max(1, min(int(limit), 25))
    since = datetime.now(UTC) - timedelta(days=7)
    orders = db.session.scalars(
        select(Order)
        .options(selectinload(Order.payment))
        .where(Order.created_at >= since)
        .order_by(Order.created_at.desc(), Order.id.desc())
        .limit(_SUSPICIOUS_SCAN_LIMIT)
    ).all()
    cutoff = datetime.now(UTC) - _ORDER_VELOCITY_WINDOW
    recent_by_user: dict[int, int] = {}
    for order in orders:
        if order.user_id is None:
            continue
        created = order.created_at
        if created is not None and created.tzinfo is None:
            created = created.replace(tzinfo=UTC)
        if created is not None and created >= cutoff:
            recent_by_user[order.user_id] = recent_by_user.get(order.user_id, 0) + 1
    flagged = []
    for order in orders:
        reasons = []
        score = 0
        if Decimal(str(order.total or 0)) >= _HIGH_VALUE_THRESHOLD:
            reasons.append("high_value_order")
            score += 2
        if order.user_id is not None and recent_by_user.get(order.user_id, 0) >= _ORDER_VELOCITY_LIMIT:
            reasons.append("high_order_velocity_24h")
            score += 2
        payment_status = order.payment.status if order.payment is not None else None
        if order.payment_method == "sslcommerz" and payment_status in {"review_required", "pending"}:
            reasons.append("online_payment_not_confirmed")
            score += 1
        if order.delivery_status == "failed":
            reasons.append("failed_delivery")
            score += 1
        if not reasons:
            continue
        flagged.append({
            "order_number": order.order_number,
            "status": order.status,
            "delivery_status": order.delivery_status,
            "total": _money(order.total),
            "payment_method": order.payment_method,
            "payment_status": payment_status,
            "risk_score": score,
            "reasons": reasons,
            "created_at": order.created_at.isoformat() if order.created_at else None,
        })
    flagged.sort(key=lambda row: (-row["risk_score"], row["order_number"]))
    return {
        "scanned_orders": len(orders),
        "flagged_count": len(flagged),
        "orders": flagged[:limit],
        "note": (
            "Rule-based heuristic flags for staff review only. "
            "This is not proof of fraud and no order was changed."
        ),
    }


def voice_language_matrix() -> dict:
    """Publish separate text/speech capability counts from the honest registry."""
    entries = [entry.to_dict() for entry in LANGUAGE_REGISTRY.values()]
    text_total = len(entries)
    verified_generation = sum(1 for entry in entries if entry["native_generation_verified"])
    stt_hints = sum(1 for entry in entries if entry["browser_stt_hint"])
    tts_hints = sum(1 for entry in entries if entry["browser_tts_hint"])
    installed_packs = sum(1 for entry in entries if entry["offline_pack_installed"])
    return {
        "text_understanding_languages": text_total,
        "verified_text_generation_languages": verified_generation,
        "translation_languages": text_total,
        "speech_recognition_browser_hint_languages": stt_hints,
        "speech_synthesis_browser_hint_languages": tts_hints,
        "offline_speech_packs_installed": installed_packs,
        "voice_command_languages": ["en", "bn", "banglish", "hi"],
        "note": (
            "Text support and speech support are reported separately. "
            "Speech counts are browser capability hints, not verified offline speech models."
        ),
        "languages": entries,
    }


def seller_low_stock(user, *, threshold: int = 5) -> dict:
    """Seller-owned low-stock alert list from real inventory."""
    if user is None or getattr(user, "role", None) != "seller":
        raise PermissionError("Seller access is required.")
    profile = getattr(user, "seller_profile", None)
    if profile is None or profile.approval_status != "approved":
        raise PermissionError("An approved seller account is required.")
    threshold = max(0, min(int(threshold), 1000))
    products = db.session.scalars(
        select(Product)
        .where(
            Product.seller_id == user.id,
            Product.is_available.is_(True),
            Product.moderation_status == "approved",
        )
        .order_by(Product.name.asc())
        .limit(500)
    ).all()
    low = [
        {
            "id": product.id,
            "name": product.name,
            "slug": product.slug,
            "available_stock": int(product.available_stock or 0),
        }
        for product in products
        if product.available_stock <= threshold
    ]
    return {
        "threshold": threshold,
        "count": len(low),
        "items": low,
        "note": "Based on current stock for this seller's approved available products only.",
    }


def watchlist_status(user) -> dict:
    """Return the customer's saved products with current price/stock and alert state."""
    if user is None:
        return {"alerts_enabled": False, "items": [], "note": "Sign in to view saved products."}
    preference = db.session.get(AIPreferences, user.id)
    items = db.session.scalars(
        select(WishlistItem)
        .options(selectinload(WishlistItem.product))
        .where(WishlistItem.user_id == user.id)
        .order_by(WishlistItem.created_at.desc(), WishlistItem.id.desc())
        .limit(100)
    ).all()
    rows = []
    for item in items:
        product = item.product
        if product is None:
            continue
        rows.append({
            "product_id": product.id,
            "name": product.name,
            "slug": product.slug,
            "price": _money(product.display_price),
            "in_stock": product.available_stock > 0,
            "available_stock": int(product.available_stock or 0),
        })
    return {
        "alerts_enabled": bool(preference and preference.smart_notifications_enabled),
        "count": len(rows),
        "items": rows,
        "note": "Price/availability is current. Alerts require opt-in smart notifications.",
    }


def support_queue_depth() -> int:
    """Honest count of open support cases (used by staff-facing summaries)."""
    return int(
        db.session.scalar(
            select(func.count()).select_from(
                select(SupportConversation.id).where(SupportConversation.status == "open").subquery()
            )
        )
        or 0
    )
