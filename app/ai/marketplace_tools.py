"""Customer assistant tools backed by the existing marketplace services."""

from __future__ import annotations

import re
import time
from collections import Counter
from decimal import Decimal, InvalidOperation

from flask import current_app, has_app_context
from sqlalchemy import func, select

from ..extensions import db
from ..models import (
    AppSetting,
    Order,
    OrderItem,
    Product,
    Review,
)
from ..services.ai_rate_limit import consume_ai_request
from ..services.cart import customer_cart_rows
from ..services.catalog import (
    get_active_categories,
    get_catalog_products,
    get_product_by_slug,
)
from .core.credit_guard import (
    ai_usage_metrics,
    hybrid_cache,
    make_scoped_cache_key,
    token_budget_guard,
)
from .core.guardrails import redact_personal_data
from .core.hybrid import (
    CAT_FAQ_QUERY,
    CAT_GENERAL_KNOWLEDGE,
    CAT_ORDER_QUERY,
    CAT_POLICY_QUERY,
    CAT_PRODUCT_SEARCH,
    CAT_SHOP_QUERY,
    CAT_STOCK_QUERY,
    CAT_UNSUPPORTED_QUERY,
    ConfidenceAssessment,
    classify_hybrid_route,
    evaluate_answer_confidence,
    match_local_faq,
    minimize_provider_context,
    should_escalate_to_online,
)
from .core.intents import detect_intent
from .core.permissions import AI_SCOPE_CUSTOMER
from .core.provider import AIService
from .core.tools import ToolRegistry
from .knowledge import (
    get_marketplace_policy_knowledge,
    get_marketplace_promotions,
    get_order_intelligence,
    get_stock_intelligence,
    resolve_shop_knowledge,
    search_products_knowledge,
)

_DECIMAL_LIMIT = Decimal("100000000")
_SEARCH_SCHEMA = {
    "type": "object",
    "properties": {
        "query": {"type": "string", "maxLength": 100},
        "max_price": {"type": "number", "minimum": 0, "maximum": 100000000},
        "min_price": {"type": "number", "minimum": 0, "maximum": 100000000},
        "category": {"type": "string", "maxLength": 100},
        "brand": {"type": "string", "maxLength": 120},
        "size": {"type": "string", "maxLength": 80},
        "attribute": {"type": "string", "maxLength": 80},
        "limit": {"type": "integer", "minimum": 1, "maximum": 8},
    },
    "additionalProperties": False,
}


def _money(value):
    return str(Decimal(str(value or 0)).quantize(Decimal("0.01")))


def _display_price(product, variant=None):
    if variant is not None and variant.price is not None:
        return variant.price
    return product.discount_price if product.discount_price is not None else product.price


def _product_summary(product: Product):
    price = _display_price(product)
    return {
        "id": product.id,
        "name": product.name,
        "slug": product.slug,
        "category": getattr(product.category, "name", None),
        "brand": product.brand_name,
        "price": _money(price),
        "stock": product.available_stock,
        "available": bool(product.is_available and product.moderation_status == "approved"
                           and product.available_stock > 0
                           and getattr(product.category, "is_active", True)),
        "description": (product.description or "")[:220],
        "variants": [
            {
                "id": item.id,
                "label": f"{item.option_name}: {item.option_value}",
                "price": _money(_display_price(product, item)),
                "stock": item.stock_quantity,
                "available": bool(item.is_active and item.stock_quantity > 0),
            }
            for item in product.variants if item.is_active
        ][:12],
    }


def _valid_money(value, field):
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValueError(f"{field} must be a valid amount.")
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ValueError(f"{field} must be a valid amount.") from None
    if not amount.is_finite() or amount < 0 or amount > _DECIMAL_LIMIT:
        raise ValueError(f"{field} is outside the supported range.")
    return amount


def search_products_tool(query="", max_price=None, min_price=None, category="", brand="", size="", attribute="", limit=5, **_kwargs):
    query = str(query or "").strip()[:100]
    upper = _valid_money(max_price, "Maximum price")
    lower = _valid_money(min_price, "Minimum price")
    if lower is not None and upper is not None and lower > upper:
        raise ValueError("Minimum price cannot exceed maximum price.")
    variant_value = str(size or attribute or "").strip()[:80] or None
    category_id = None
    if category:
        from ..models import Category

        category_row = db.session.scalar(select(Category).where(
            Category.is_active.is_(True), Category.name.ilike(str(category).strip()[:100])
        ))
        category_id = category_row.id if category_row else -1
    products, _page = get_catalog_products(
        page=1, per_page=max(1, min(int(limit), 8)), query=query,
        category_id=category_id,
        min_price=lower, max_price=upper,
        brand_name=str(brand or "").strip()[:120],
        in_stock=True,
        variant_value=variant_value,
    )
    return [_product_summary(product) for product in products]


def get_product_tool(slug="", **_kwargs):
    if not isinstance(slug, str) or not slug or len(slug) > 180:
        raise ValueError("A valid product slug is required.")
    product = get_product_by_slug(slug)
    if (product is None or product.moderation_status != "approved" or not product.is_available
            or product.available_stock < 1 or not getattr(product.category, "is_active", True)):
        return {"error": "Product not found."}
    return _product_summary(product)


def compare_products_tool(slugs=None, **_kwargs):
    if not isinstance(slugs, list) or not 2 <= len(slugs) <= 3:
        raise ValueError("Choose two or three product slugs to compare.")
    products = []
    for slug in slugs:
        if not isinstance(slug, str) or len(slug) > 180:
            raise ValueError("Product identifiers are invalid.")
        product = get_product_by_slug(slug.strip())
        if (product is not None and product.moderation_status == "approved"
                and product.is_available and product.available_stock > 0
                and getattr(product.category, "is_active", True)):
            products.append(_product_summary(product))
    return products


def get_categories_tool(limit=10, **_kwargs):
    cache_key = "ai_public_active_categories"
    cache = current_app.extensions.setdefault("ai_public_cache", {}) if has_app_context() else {}
    cached = cache.get(cache_key)
    if cached and cached[0] > time.monotonic():
        rows = [dict(item) for item in cached[1]]
    else:
        categories = get_active_categories()
        rows = [{"name": item.name, "slug": item.slug,
                 "description": (item.description or "")[:180]} for item in categories[:100]]
        if has_app_context():
            cache[cache_key] = (time.monotonic() + 60, rows)
    return rows[: max(1, min(int(limit), 20))]


def get_recommendations_tool(user=None, category="", query="", max_price=None, limit=5, **_kwargs):
    upper = _valid_money(max_price, "Maximum price")
    category_id = None
    if category:
        from ..models import Category

        row = db.session.scalar(select(Category).where(
            Category.is_active.is_(True), Category.name.ilike(str(category).strip()[:100])
        ))
        category_id = row.id if row else -1

    signals = set()
    purchased_product_ids = set()
    if user is not None and getattr(user, "role", None) == "customer":
        from ..models import RecentViewedProduct, WishlistItem

        for model in (RecentViewedProduct, WishlistItem):
            product_id = db.session.scalar(
                select(model.product_id).where(model.user_id == user.id)
                .order_by(model.id.desc()).limit(1)
            )
            if product_id:
                product = db.session.get(Product, product_id)
                if product:
                    signals.add(product.category_id)
        for row in customer_cart_rows(user.id):
            signals.add(row["product"].category_id)
        recent_orders = db.session.scalars(
            select(Order).where(Order.user_id == user.id)
            .order_by(Order.created_at.desc()).limit(10)
        ).all()
        for order in recent_orders:
            for line in order.items:
                if line.product_id:
                    purchased_product_ids.add(line.product_id)
                    product = db.session.get(Product, line.product_id)
                    if product:
                        signals.add(product.category_id)
    if category_id is None and signals:
        category_id = next(iter(signals))

    popularity = dict(db.session.execute(
        select(OrderItem.product_id, func.sum(OrderItem.quantity))
        .where(OrderItem.product_id.is_not(None))
        .group_by(OrderItem.product_id)
        .order_by(func.sum(OrderItem.quantity).desc())
        .limit(100)
    ).all())
    products, _page = get_catalog_products(
        page=1, per_page=max(10, min(int(limit) * 4, 40)),
        query=str(query or "")[:100], category_id=category_id,
        max_price=upper, in_stock=True,
    )
    category_counts = Counter(signals)
    cart_ids = {row["product"].id for row in customer_cart_rows(user.id)} if user is not None and getattr(user, "role", None) == "customer" else set()
    products.sort(key=lambda item: (
        -(int(item.id in purchased_product_ids or item.id in cart_ids)),
        -int(popularity.get(item.id, 0)),
        -int(category_counts.get(item.category_id, 0)),
        not item.is_featured, item.id,
    ))
    return [_product_summary(item) for item in products[: max(1, min(int(limit), 8))]]


def get_frequently_bought_together_tool(user=None, product_slug="", limit=5, **_kwargs):
    """Use real co-purchases from completed/non-cancelled orders, never model guesses."""
    product = get_product_by_slug(str(product_slug).strip())
    if (not product or product.moderation_status != "approved" or not product.is_available
            or not getattr(product.category, "is_active", True)):
        return []
    matching_orders = select(OrderItem.order_id).where(OrderItem.product_id == product.id).subquery()
    counts = dict(db.session.execute(
        select(OrderItem.product_id, func.sum(OrderItem.quantity))
        .join(Order, Order.id == OrderItem.order_id)
        .where(OrderItem.order_id.in_(select(matching_orders.c.order_id)),
               OrderItem.product_id.is_not(None), OrderItem.product_id != product.id,
               Order.status.notin_(("cancelled", "refunded")))
        .group_by(OrderItem.product_id)
        .order_by(func.sum(OrderItem.quantity).desc()).limit(20)
    ).all())
    if not counts:
        return []
    rows = db.session.scalars(select(Product).where(
        Product.id.in_(counts), Product.is_available.is_(True), Product.moderation_status == "approved",
    )).all()
    rows.sort(key=lambda item: (-counts.get(item.id, 0), item.id))
    return [{**_product_summary(item), "co_purchase_units": int(counts[item.id])}
            for item in rows[: max(1, min(int(limit), 8))] if item.available_stock > 0]


def get_customer_cart_tool(user=None, **_kwargs):
    if user is None or getattr(user, "role", None) != "customer":
        raise ValueError("Sign in as a customer to view the cart.")
    rows = customer_cart_rows(user.id)
    cart = []
    subtotal = Decimal("0.00")
    for row in rows:
        product, variant = row["product"], row["variant"]
        line_total = Decimal(str(row["subtotal"]))
        subtotal += line_total
        cart.append({
            "item_key": row["item"].item_key,
            "product_id": product.id,
            "product": product.name,
            "slug": product.slug,
            "variant_id": variant.id if variant else None,
            "variant": f"{variant.option_name}: {variant.option_value}" if variant else None,
            "quantity": int(row["quantity"]),
            "price": _money(row["price"]),
            "subtotal": _money(line_total),
            "available_stock": int(row["stock"]),
        })
    return {"items": cart, "subtotal": _money(subtotal), "count": len(cart)}


def propose_cart_change_tool(user=None, action="", product_slug="", quantity=1, variant_id=None, item_key="", **_kwargs):
    if user is None or getattr(user, "role", None) != "customer":
        raise ValueError("Sign in as a customer before changing the cart.")
    if action not in {"add", "set_quantity", "remove"}:
        raise ValueError("Choose a supported cart action.")
    if action == "add":
        product = get_product_by_slug(str(product_slug).strip())
        if not product or product.moderation_status != "approved":
            raise ValueError("That product is unavailable.")
        variants = [item for item in product.variants if item.is_active]
        variant = next((item for item in variants if item.id == variant_id), None) if variant_id else None
        if variants and variant is None:
            if len(variants) == 1:
                variant = variants[0]
            else:
                return {"needs_variant": True, "product": _product_summary(product)}
        if not variants and variant_id is not None:
            raise ValueError("That product option is unavailable.")
        stock = variant.stock_quantity if variant else product.stock_quantity
        if stock < 1 or not 1 <= int(quantity) <= min(stock, 20):
            raise ValueError("That quantity is not available.")
        return {
            "requires_confirmation": True, "action": action,
            "product_id": product.id, "variant_id": variant.id if variant else None,
            "product_slug": product.slug,
            "quantity": int(quantity), "product": product.name,
            "price": _money(_display_price(product, variant)),
        }
    rows = customer_cart_rows(user.id)
    row = next((item for item in rows if item["item"].item_key == item_key), None)
    if row is None:
        raise ValueError("That item is not in your cart.")
    target_quantity = 0 if action == "remove" else int(quantity)
    if target_quantity < 0 or target_quantity > 20 or target_quantity > row["stock"]:
        raise ValueError("That quantity is not available.")
    return {
        "requires_confirmation": True, "action": action,
        "item_key": row["item"].item_key, "quantity": target_quantity,
        "product_id": row["product"].id, "product": row["product"].name,
        "price": _money(row["price"]),
    }


def get_customer_orders_tool(user=None, limit=5, **_kwargs):
    if user is None or getattr(user, "role", None) != "customer":
        raise ValueError("Sign in as a customer to view orders.")
    orders = db.session.scalars(
        select(Order).where(Order.user_id == user.id)
        .order_by(Order.created_at.desc()).limit(max(1, min(int(limit), 10)))
    ).all()
    return [{
        "order_number": order.order_number,
        "status": order.status,
        "delivery_status": order.delivery_status,
        "total": _money(order.total),
        "created_at": order.created_at.isoformat() if order.created_at else None,
    } for order in orders]


def get_customer_order_tool(user=None, order_number="", **_kwargs):
    if user is None or getattr(user, "role", None) != "customer":
        raise ValueError("Sign in as a customer to view an order.")
    if not isinstance(order_number, str) or not 1 <= len(order_number) <= 50:
        raise ValueError("Provide a valid order number.")
    order = db.session.scalar(select(Order).where(
        Order.order_number == order_number.strip(), Order.user_id == user.id
    ))
    if order is None:
        return {"error": "Order not found."}
    return {
        "order_number": order.order_number, "status": order.status,
        "delivery_status": order.delivery_status, "total": _money(order.total),
        "created_at": order.created_at.isoformat() if order.created_at else None,
        "items": [{"product": item.product_name, "quantity": item.quantity,
                   "subtotal": _money(item.subtotal)} for item in order.items],
        "return_status": order.return_request.status if order.return_request else None,
    }


def get_store_policy_tool(**_kwargs):
    setting = db.session.get(AppSetting, 1)
    return {
        "return_window_days": setting.seller_return_window_days if setting else None,
        "return_instruction": "Check the order page for this order's eligibility and submit a return request there.",
        "delivery_instruction": "Delivery status and timing for a placed order are shown in the customer's order page.",
        "verified_policy": bool(setting and setting.seller_return_window_days),
    }


def get_support_info_tool(user=None, **_kwargs):
    try:
        sender = (current_app.config.get("SUPPORT_EMAIL") or "").strip()
        url = (current_app.config.get("TELEGRAM_SUPPORT_URL") or "").strip()
        from flask import url_for
        support_page = url_for("support.customer_cases") if user is not None and getattr(user, "role", None) == "customer" else None
    except RuntimeError:
        sender = url = support_page = ""
    return {"email": sender or None, "support_url": url or None,
            "support_page": support_page or None,
            "message": "If the assistant cannot verify an answer, contact marketplace support."}


def get_review_summary_source(product_slug="", **_kwargs):
    product = get_product_by_slug(str(product_slug).strip())
    if not product or product.moderation_status != "approved":
        return {"error": "Product not found."}
    reviews = db.session.scalars(
        select(Review).where(Review.product_id == product.id, Review.status == "approved")
        .order_by(Review.created_at.desc()).limit(40)
    ).all()
    return {
        "product": product.name,
        "count": len(reviews),
        "average_rating": (
            round(sum(review.rating for review in reviews) / len(reviews), 1) if reviews else None
        ),
        "reviews": [redact_personal_data(review.comment[:500]) for review in reviews if review.comment][:20],
    }


def search_shops_tool(query="", limit=5, **_kwargs):
    return resolve_shop_knowledge(query=str(query or "").strip()[:100], limit=limit)


def get_active_promotions_tool(limit=8, **_kwargs):
    return get_marketplace_promotions(limit=limit)


def get_order_timeline_tool(user=None, order_number="", limit=5, **_kwargs):
    return get_order_intelligence(
        user=user,
        order_number=str(order_number or "").strip()[:40] or None,
        limit=limit,
    )


def navigate_marketplace_tool(user=None, destination="", **_kwargs):
    from ..services.autonomous_shopping import resolve_navigation

    result = resolve_navigation(str(destination or "").strip().lower(), user)
    if not result.get("ok"):
        raise ValueError(result.get("message") or "That page is not available.")
    return result


def track_delivery_tool(user=None, order_number="", **_kwargs):
    from ..services.autonomous_shopping import track_delivery

    result = track_delivery(user, str(order_number or "").strip()[:40])
    if not result.get("ok"):
        raise ValueError(result.get("message") or "Order not found.")
    return result


def get_saved_addresses_tool(user=None, **_kwargs):
    from ..services.addresses import address_to_dict, list_addresses

    if user is None:
        raise ValueError("Sign in to view saved addresses.")
    return [
        {
            "id": row.id,
            "label": row.label,
            "formatted_address": address_to_dict(row)["formatted_address"],
            "is_default": bool(row.is_default),
        }
        for row in list_addresses(user)
    ]


def check_shopping_list_tool(text="", **_kwargs):
    from ..services.autonomous_shopping import (
        build_order_preview,
        parse_shopping_list,
        verify_shopping_items,
    )

    parsed = parse_shopping_list(str(text or "")[:2000])
    verified = verify_shopping_items(parsed)
    preview = build_order_preview(verified)
    return {"items": verified, "preview": preview}


def budget_products_tool(max_price=0, query="", min_price=None, limit=5, **_kwargs):
    from ..services.marketplace_intelligence import budget_recommendations

    return budget_recommendations(
        Decimal(str(max_price)), query=str(query or "")[:100], min_price=min_price, limit=limit
    )


def cheapest_seller_tool(query="", limit=5, **_kwargs):
    from ..services.marketplace_intelligence import cheapest_available_for_query

    return cheapest_available_for_query(str(query or "")[:100], limit=limit)


def product_alternatives_tool(product_id=0, limit=5, **_kwargs):
    from ..services.marketplace_intelligence import product_alternatives

    return product_alternatives(int(product_id), limit=limit)


def review_sentiment_tool(slug="", **_kwargs):
    from ..services.marketplace_intelligence import review_sentiment

    return review_sentiment(str(slug or "")[:180])


def get_watchlist_status_tool(user=None, **_kwargs):
    from ..services.marketplace_intelligence import watchlist_status

    return watchlist_status(user)


def legacy_ai_capability_tool(capability="", payload=None, **_kwargs):
    from .core.legacy_bridge import run_capability

    return run_capability(str(capability or "")[:64], payload if payload is not None else {})


def legacy_ai_capabilities_tool(**_kwargs):
    from .core.legacy_bridge import capability_catalog

    return capability_catalog()


def build_customer_tool_registry(max_tool_calls=5):
    registry = ToolRegistry(max_calls=max_tool_calls)
    registry.register("search_products", search_products_tool, scope=AI_SCOPE_CUSTOMER,
                      description="Search actual approved, available catalog items using text and filters.",
                      parameters=_SEARCH_SCHEMA)
    registry.register("get_product", get_product_tool, scope=AI_SCOPE_CUSTOMER,
                      description="Read one approved product by its catalog slug.",
                      parameters={"type": "object", "properties": {"slug": {"type": "string", "maxLength": 180}}, "required": ["slug"], "additionalProperties": False})
    registry.register("compare_products", compare_products_tool, scope=AI_SCOPE_CUSTOMER,
                      description="Compare two or three approved catalog products by slug.",
                      parameters={"type": "object", "properties": {"slugs": {"type": "array", "minItems": 2, "maxItems": 3, "items": {"type": "string", "maxLength": 180}}}, "required": ["slugs"], "additionalProperties": False})
    registry.register("get_categories", get_categories_tool, scope=AI_SCOPE_CUSTOMER,
                      description="List active marketplace categories.",
                      parameters={"type": "object", "properties": {"limit": {"type": "integer", "minimum": 1, "maximum": 20}}, "additionalProperties": False})
    registry.register("search_shops", search_shops_tool, scope=AI_SCOPE_CUSTOMER,
                      description="Search approved public shops/stores and their published products.",
                      parameters={"type": "object", "properties": {"query": {"type": "string", "maxLength": 100}, "limit": {"type": "integer", "minimum": 1, "maximum": 10}}, "additionalProperties": False})
    registry.register("get_active_promotions", get_active_promotions_tool, scope=AI_SCOPE_CUSTOMER,
                      description="List currently active public coupon codes and promotions.",
                      parameters={"type": "object", "properties": {"limit": {"type": "integer", "minimum": 1, "maximum": 12}}, "additionalProperties": False})
    registry.register("get_recommendations", get_recommendations_tool, scope=AI_SCOPE_CUSTOMER,
                      description="Rank available products using actual catalog and customer context.",
                      parameters={"type": "object", "properties": {"category": {"type": "string", "maxLength": 100}, "query": {"type": "string", "maxLength": 100}, "max_price": {"type": "number", "minimum": 0, "maximum": 100000000}, "limit": {"type": "integer", "minimum": 1, "maximum": 8}}, "additionalProperties": False})
    registry.register("get_frequently_bought_together", get_frequently_bought_together_tool,
                      scope=AI_SCOPE_CUSTOMER,
                      description="Read real products purchased in the same completed customer orders.",
                      parameters={"type": "object", "properties": {
                          "product_slug": {"type": "string", "maxLength": 180},
                          "limit": {"type": "integer", "minimum": 1, "maximum": 8},
                      }, "required": ["product_slug"], "additionalProperties": False})
    registry.register("get_customer_cart", get_customer_cart_tool, scope=AI_SCOPE_CUSTOMER,
                      description="Read the authenticated customer's current cart.")
    registry.register("propose_cart_change", propose_cart_change_tool, scope=AI_SCOPE_CUSTOMER,
                      description="Propose a cart change for the customer to confirm; never checks out.",
                      parameters={"type": "object", "properties": {"action": {"type": "string", "enum": ["add", "set_quantity", "remove"]}, "product_slug": {"type": "string", "maxLength": 180}, "quantity": {"type": "integer", "minimum": 0, "maximum": 20}, "variant_id": {"type": "integer", "minimum": 1}, "item_key": {"type": "string", "maxLength": 80}}, "required": ["action"], "additionalProperties": False})
    registry.register("get_customer_orders", get_customer_orders_tool, scope=AI_SCOPE_CUSTOMER,
                      description="List only the authenticated customer's own recent orders.",
                      parameters={"type": "object", "properties": {"limit": {"type": "integer", "minimum": 1, "maximum": 10}}, "additionalProperties": False})
    registry.register("get_customer_order", get_customer_order_tool, scope=AI_SCOPE_CUSTOMER,
                      description="Read one order belonging to the authenticated customer.",
                      parameters={"type": "object", "properties": {"order_number": {"type": "string", "maxLength": 50}}, "required": ["order_number"], "additionalProperties": False})
    registry.register("get_order_timeline", get_order_timeline_tool, scope=AI_SCOPE_CUSTOMER,
                      description="Read ownership-scoped order status and latest delivery event timeline.",
                      parameters={"type": "object", "properties": {"order_number": {"type": "string", "maxLength": 40}, "limit": {"type": "integer", "minimum": 1, "maximum": 10}}, "additionalProperties": False})
    registry.register("get_store_policy", get_store_policy_tool, scope=AI_SCOPE_CUSTOMER,
                      description="Return verifiable store policy and support instructions.")
    registry.register("get_support_info", get_support_info_tool, scope=AI_SCOPE_CUSTOMER,
                      description="Return configured human support contacts.")
    registry.register("get_review_summary_source", get_review_summary_source, scope=AI_SCOPE_CUSTOMER,
                      description="Return approved public reviews and ratings for a product.",
                      parameters={"type": "object", "properties": {"product_slug": {"type": "string", "maxLength": 180}}, "required": ["product_slug"], "additionalProperties": False})
    registry.register("navigate_marketplace", navigate_marketplace_tool, scope=AI_SCOPE_CUSTOMER,
                      description="Resolve an approved marketplace page route from the allowlist.",
                      parameters={"type": "object", "properties": {"destination": {"type": "string", "maxLength": 40}}, "required": ["destination"], "additionalProperties": False})
    registry.register("track_delivery", track_delivery_tool, scope=AI_SCOPE_CUSTOMER,
                      description="Read the authenticated customer's real delivery record and timeline.",
                      parameters={"type": "object", "properties": {"order_number": {"type": "string", "maxLength": 40}}, "required": ["order_number"], "additionalProperties": False})
    registry.register("get_saved_addresses", get_saved_addresses_tool, scope=AI_SCOPE_CUSTOMER,
                      description="List the authenticated user's own saved delivery addresses.")
    registry.register("check_shopping_list", check_shopping_list_tool, scope=AI_SCOPE_CUSTOMER,
                      description="Read-only shopping list parser, stock check and preview.",
                      parameters={"type": "object", "properties": {"text": {"type": "string", "maxLength": 2000}}, "required": ["text"], "additionalProperties": False})
    registry.register("budget_recommendations", budget_products_tool, scope=AI_SCOPE_CUSTOMER,
                      description="List in-stock products whose current price fits a customer budget.",
                      parameters={"type": "object", "properties": {
                          "max_price": {"type": "number", "minimum": 0, "maximum": 100000000},
                          "min_price": {"type": "number", "minimum": 0, "maximum": 100000000},
                          "query": {"type": "string", "maxLength": 100},
                          "limit": {"type": "integer", "minimum": 1, "maximum": 8},
                      }, "required": ["max_price"], "additionalProperties": False})
    registry.register("cheapest_seller", cheapest_seller_tool, scope=AI_SCOPE_CUSTOMER,
                      description="Find the cheapest currently available verified listings for a query.",
                      parameters={"type": "object", "properties": {
                          "query": {"type": "string", "maxLength": 100, "minLength": 1},
                          "limit": {"type": "integer", "minimum": 1, "maximum": 8},
                      }, "required": ["query"], "additionalProperties": False})
    registry.register("product_alternatives", product_alternatives_tool, scope=AI_SCOPE_CUSTOMER,
                      description="Suggest in-stock same-category product alternatives.",
                      parameters={"type": "object", "properties": {
                          "product_id": {"type": "integer", "minimum": 1},
                          "limit": {"type": "integer", "minimum": 1, "maximum": 8},
                      }, "required": ["product_id"], "additionalProperties": False})
    registry.register("review_sentiment_summary", review_sentiment_tool, scope=AI_SCOPE_CUSTOMER,
                      description="Summarize approved review ratings by product slug.",
                      parameters={"type": "object", "properties": {
                          "slug": {"type": "string", "maxLength": 180, "minLength": 1},
                      }, "required": ["slug"], "additionalProperties": False})
    registry.register("get_watchlist_status", get_watchlist_status_tool, scope=AI_SCOPE_CUSTOMER,
                      description="Show the signed-in customer's saved products and current stock.")
    registry.register("legacy_ai_capabilities", legacy_ai_capabilities_tool, scope=AI_SCOPE_CUSTOMER,
                      description="List connected legacy AI reasoning capabilities and their input schemas.")
    registry.register("legacy_ai_capability", legacy_ai_capability_tool, scope=AI_SCOPE_CUSTOMER,
                      description=(
                          "Run one read-only legacy AI capability (task planning, hypothesis inference, "
                          "quantitative solve/verify, knowledge index search/audit) with bounded input."
                      ),
                      parameters={"type": "object", "properties": {
                          "capability": {
                              "type": "string",
                              "enum": [
                                  "plan_tasks",
                                  "infer_hypotheses",
                                  "solve_quantitative",
                                  "verify_quantitative",
                                  "search_knowledge_index",
                                  "audit_knowledge_index",
                              ],
                          },
                          "payload": {"type": "object"},
                      }, "required": ["capability"], "additionalProperties": False})
    return registry


def _is_provider_configured() -> bool:
    if not has_app_context():
        return False
    config = current_app.config
    provider = str(config.get("AI_PROVIDER") or "").strip().lower()
    return bool(
        config.get("AI_ENABLED")
        and provider not in {"", "disabled", "none"}
        and config.get("AI_API_KEY")
        and config.get("AI_MODEL")
        and config.get("AI_BASE_URL")
    )


def _is_private_stock_report_query(prompt: str) -> bool:
    lowered = str(prompt or "").lower()
    return any(tok in lowered for tok in (
        "low stock", "low-stock", "inventory report", "inventory level",
        "inventory summary", "stock summary", "stock count", "stock report",
        "কম স্টক", "স্টক রিপোর্ট", "মজুদ রিপোর্ট", "stock kom",
    ))


def _is_private_customer_prompt(prompt: str, route_category: str, detected_intent: str) -> bool:
    if route_category in {CAT_ORDER_QUERY, CAT_STOCK_QUERY}:
        return True
    if detected_intent in {"cart_view", "cart_mutate", "order_lookup", "order_cancel_guidance", "support_ticket"}:
        return True
    lowered = str(prompt or "").lower()
    return any(tok in lowered for tok in ("cart", "basket", "my order", "কার্ট", "অর্ডার"))


def _with_hybrid_meta(
    response: dict,
    *,
    route_category: str,
    answer_source: str,
    confidence: float,
    confidence_tier: str,
    escalated_to_online: bool = False,
    escalation_reason: str = "answered_locally_from_db",
    cache_hit: bool = False,
    data_freshness: str = "live_database",
    as_of: str | None = None,
    shops: list | None = None,
    stock_summary: dict | None = None,
    orders: list | None = None,
    promotions: list | None = None,
    permission_denied: bool = False,
    provider: str | None = None,
    model: str | None = None,
    usage: dict | None = None,
) -> dict:
    enriched = dict(response)
    enriched["route_category"] = route_category
    enriched["answer_source"] = answer_source
    enriched["confidence"] = confidence
    enriched["confidence_tier"] = confidence_tier
    enriched["escalated_to_online"] = escalated_to_online
    enriched["escalation_reason"] = escalation_reason
    enriched["cache_hit"] = cache_hit
    enriched["data_freshness"] = data_freshness
    if as_of:
        enriched["as_of"] = as_of
    if shops is not None:
        enriched["shops"] = shops
    if stock_summary is not None:
        enriched["stock_summary"] = stock_summary
    if orders is not None:
        enriched["orders"] = orders
    if promotions is not None:
        enriched["promotions"] = promotions
    if permission_denied:
        enriched["permission_denied"] = True
    if provider:
        enriched["provider"] = provider
    if model:
        enriched["model"] = model
    if usage is not None:
        enriched["usage"] = usage
    return enriched


def _format_local_response(text: str, *, user, route, detected):
    """Resolve marketplace/database/FAQ requests strictly from local authoritative sources."""
    as_of = None
    shops = None
    orders = None
    promotions = None
    db_retrieval_failed = False

    # 1. Static verified FAQ match (EN / BN / Banglish)
    if route.category == CAT_FAQ_QUERY and detected.intent != "support_info":
        faq = match_local_faq(text, detected.language)
        if faq:
            conf = evaluate_answer_confidence(
                intent_reliability=0.92,
                entity_resolved=True,
                result_complete=True,
                data_freshness=0.9,
                permission_verified=True,
                tool_succeeded=True,
            )
            return _with_hybrid_meta(
                _tool_result(faq, {"faq": True}, "local_faq"),
                route_category=route.category,
                answer_source="local_faq",
                confidence=conf.score,
                confidence_tier=conf.tier,
                escalation_reason="answered_locally_from_faq",
                data_freshness="verified_policy",
                provider="local_faq",
            ), False, False

    if not has_app_context():
        answer = "AI is currently unavailable. Please use the standard catalog search or contact support."
        conf = evaluate_answer_confidence(
            intent_reliability=0.4,
            entity_resolved=False,
            result_complete=False,
            data_freshness=0.0,
            permission_verified=True,
            tool_succeeded=False,
        )
        return _with_hybrid_meta(
            {"ok": False, "scope": AI_SCOPE_CUSTOMER, "answer": answer, "data": "", "products": [], "fallback": answer, "tools_used": []},
            route_category=route.category,
            answer_source="local_fallback",
            confidence=conf.score,
            confidence_tier=conf.tier,
            escalation_reason="app_context_unavailable",
            data_freshness="unavailable",
            provider="local_fallback",
        ), False, True

    # 2. Live stock intelligence (strictly RBAC-scoped for private reports; public lookup for product availability)
    if route.category == CAT_STOCK_QUERY:
        if _is_private_stock_report_query(text):
            try:
                stock_data = get_stock_intelligence(user=user, query="")
            except Exception:
                db.session.rollback()
                db_retrieval_failed = True
                conf = evaluate_answer_confidence(
                    intent_reliability=0.85,
                    entity_resolved=True,
                    result_complete=False,
                    data_freshness=0.0,
                    permission_verified=True,
                    tool_succeeded=False,
                )
                return _with_hybrid_meta(
                    _tool_result("Live inventory data could not be loaded right now. Please try again shortly.", {}, "get_stock_intelligence"),
                    route_category=route.category,
                    answer_source="local_fallback",
                    confidence=conf.score,
                    confidence_tier=conf.tier,
                    escalation_reason="never_guess_live_stock_or_order",
                    data_freshness="unavailable",
                    provider="marketplace_tools",
                ), False, True

            if stock_data.get("permission_denied"):
                conf = evaluate_answer_confidence(
                    intent_reliability=0.9,
                    entity_resolved=True,
                    result_complete=True,
                    data_freshness=1.0,
                    permission_verified=False,
                    tool_succeeded=True,
                )
                return _with_hybrid_meta(
                    _tool_result(stock_data["error"], stock_data, "get_stock_intelligence"),
                    route_category=route.category,
                    answer_source="database",
                    confidence=conf.score,
                    confidence_tier=conf.tier,
                    escalation_reason="permission_denied_authoritative",
                    as_of=stock_data.get("as_of"),
                    permission_denied=True,
                    provider="database_knowledge",
                ), True, False

            low_count = stock_data["low_stock_count"]
            out_count = stock_data["out_of_stock_count"]
            answer = (
                f"Live inventory check: {stock_data['in_stock_count']} in stock, "
                f"{low_count} low stock (≤{stock_data['low_stock_threshold']}), and "
                f"{out_count} out of stock across {stock_data['total_products']} products."
            )
            conf = evaluate_answer_confidence(
                intent_reliability=0.94,
                entity_resolved=True,
                result_complete=True,
                data_freshness=1.0,
                permission_verified=True,
                tool_succeeded=True,
            )
            return _with_hybrid_meta(
                _tool_result(answer, stock_data, "get_stock_intelligence"),
                route_category=route.category,
                answer_source="database",
                confidence=conf.score,
                confidence_tier=conf.tier,
                as_of=stock_data.get("as_of"),
                stock_summary=stock_data,
                provider="database_knowledge",
            ), False, False

        # Public product availability / out-of-stock catalog lookup
        lowered_stock = text.lower()
        is_out_of_stock_query = any(
            tok in lowered_stock for tok in ("out of stock", "out-of-stock", "stockout", "স্টক শেষ")
        )
        clean_term = re.sub(
            r"(?i)\b(?:which|what|products?|items?|are|is|in|out|of|stock|stockout|available|availability|how|much|many|left|check|ache|kina|স্টক|শেষ|আছে|কিনা|মজুদ)\b",
            " ",
            text,
        )
        clean_term = re.sub(r"\s+", " ", clean_term).strip(" ,.?")[:100]
        try:
            product_data = search_products_knowledge(
                query=clean_term,
                in_stock_only=False,
                out_of_stock_only=is_out_of_stock_query,
                limit=6,
            )
        except Exception:
            db.session.rollback()
            return _with_hybrid_meta(
                _tool_result("Live product stock could not be verified right now. Please try again shortly.", [], "search_products"),
                route_category=route.category,
                answer_source="local_fallback",
                confidence=0.35,
                confidence_tier="low",
                escalation_reason="never_guess_live_stock_or_order",
                data_freshness="unavailable",
                provider="database_knowledge",
            ), False, True
        items = product_data["products"]
        if is_out_of_stock_query:
            if items:
                names = ", ".join(item["name"] for item in items[:5])
                answer = f"Out-of-stock approved products ({len(items)}): {names}."
            else:
                answer = "All active approved products are currently in stock."
        elif items:
            summary = "; ".join(
                f"{item['name']}: {item['stock_state'].replace('_', ' ')} ({item['stock']} left, BDT {item['price']})"
                for item in items[:3]
            )
            answer = f"Live availability from the database: {summary}."
        else:
            answer = "No matching approved products were found to verify stock."
        conf = evaluate_answer_confidence(
            intent_reliability=0.9,
            entity_resolved=bool(items),
            result_complete=bool(items),
            data_freshness=1.0,
            permission_verified=True,
            tool_succeeded=True,
        )
        return _with_hybrid_meta(
            _tool_result(answer, product_data, "search_products", products=items),
            route_category=route.category,
            answer_source="database",
            confidence=conf.score,
            confidence_tier=conf.tier,
            as_of=product_data.get("as_of"),
            provider="database_knowledge",
        ), False, False

    # 3. Live shop/seller directory intelligence (public approved stores only)
    if route.category == CAT_SHOP_QUERY:
        try:
            shop_data = resolve_shop_knowledge(query=text, limit=5)
        except Exception:
            db.session.rollback()
            return _with_hybrid_meta(
                _tool_result("Shop directory data is temporarily unavailable.", {}, "search_shops"),
                route_category=route.category,
                answer_source="local_fallback",
                confidence=0.35,
                confidence_tier="low",
                data_freshness="unavailable",
                provider="database_knowledge",
            ), False, True
        shops = shop_data["shops"]
        if shops:
            names = ", ".join(f"{s['store_name']} ({s['product_count']} products)" for s in shops[:4])
            answer = f"Approved NexHaat shops from the live directory: {names}."
        else:
            answer = "No matching approved shops were found in the directory."
        conf = evaluate_answer_confidence(
            intent_reliability=0.88,
            entity_resolved=bool(shops),
            result_complete=bool(shops),
            data_freshness=1.0,
            permission_verified=True,
            tool_succeeded=True,
        )
        return _with_hybrid_meta(
            _tool_result(answer, shop_data, "search_shops", products=shop_data.get("products", [])),
            route_category=route.category,
            answer_source="database",
            confidence=conf.score,
            confidence_tier=conf.tier,
            as_of=shop_data.get("as_of"),
            shops=shops,
            provider="database_knowledge",
        ), False, False

    # 4. Live ownership-scoped order lookup & event timeline
    if route.category == CAT_ORDER_QUERY:
        order_number = detected.entities.get("order_number")
        try:
            order_data = get_order_intelligence(user=user, order_number=order_number, limit=5)
        except Exception:
            db.session.rollback()
            return _with_hybrid_meta(
                _tool_result("Live order information could not be loaded right now. Please try again shortly.", {}, "get_order_timeline"),
                route_category=route.category,
                answer_source="local_fallback",
                confidence=0.35,
                confidence_tier="low",
                escalation_reason="never_guess_live_stock_or_order",
                data_freshness="unavailable",
                provider="database_knowledge",
            ), False, True

        if order_data.get("permission_denied"):
            conf = evaluate_answer_confidence(
                intent_reliability=0.92,
                entity_resolved=True,
                result_complete=True,
                data_freshness=1.0,
                permission_verified=False,
                tool_succeeded=True,
            )
            return _with_hybrid_meta(
                _tool_result(order_data["error"], order_data, "get_order_timeline"),
                route_category=route.category,
                answer_source="database",
                confidence=conf.score,
                confidence_tier=conf.tier,
                escalation_reason="permission_denied_authoritative",
                as_of=order_data.get("as_of"),
                permission_denied=True,
                provider="database_knowledge",
            ), True, False

        orders = order_data["orders"]
        if orders:
            top = orders[0]
            answer = (
                f"Live order status: {top['order_number']} is {top['status']} "
                f"(delivery: {top['delivery_status']}, total: BDT {top['total']})."
            )
        else:
            answer = (
                f"No order matching {order_number} was found in your account."
                if order_number
                else "You do not have any orders in your account yet."
            )
        conf = evaluate_answer_confidence(
            intent_reliability=0.95,
            entity_resolved=bool(orders) or not order_number,
            result_complete=True,
            data_freshness=1.0,
            permission_verified=True,
            tool_succeeded=True,
        )
        return _with_hybrid_meta(
            _tool_result(answer, order_data, "get_order_timeline"),
            route_category=route.category,
            answer_source="database",
            confidence=conf.score,
            confidence_tier=conf.tier,
            as_of=order_data.get("as_of"),
            orders=orders,
            provider="database_knowledge",
        ), False, False

    # 5. Live active promotions / coupon codes
    if detected.intent == "promotions_query" or route.reason == "live_promotions_lookup":
        try:
            promo_data = get_marketplace_promotions(limit=8)
        except Exception:
            db.session.rollback()
            promo_data = {"promotions": [], "count": 0, "as_of": None}
            db_retrieval_failed = True
        promotions = promo_data.get("promotions", [])
        if promotions:
            listed = ", ".join(f"{p['code']} ({p['discount_value']} {p['discount_type']})" for p in promotions[:4])
            answer = f"Currently active promotions from the database: {listed}."
        else:
            answer = "There are no active promotional coupon codes right now."
        conf = evaluate_answer_confidence(
            intent_reliability=0.9,
            entity_resolved=True,
            result_complete=not db_retrieval_failed,
            data_freshness=1.0 if not db_retrieval_failed else 0.0,
            permission_verified=True,
            tool_succeeded=not db_retrieval_failed,
        )
        return _with_hybrid_meta(
            _tool_result(answer, promo_data, "get_active_promotions"),
            route_category=route.category,
            answer_source="database" if not db_retrieval_failed else "local_fallback",
            confidence=conf.score,
            confidence_tier=conf.tier,
            as_of=promo_data.get("as_of"),
            promotions=promotions,
            provider="database_knowledge",
        ), False, db_retrieval_failed

    # 6. Verified store policy from AppSetting
    if route.category == CAT_POLICY_QUERY:
        try:
            policy_data = get_marketplace_policy_knowledge()
            as_of = policy_data.get("as_of")
            window = policy_data.get("return_window_days")
            fee = policy_data.get("delivery_fee")
            if window:
                answer = (
                    f"Store policy ({policy_data.get('app_name', 'NexHaat')}): "
                    f"return window is {window} days for eligible delivered orders, "
                    f"and standard base delivery fee is BDT {fee}."
                )
            else:
                answer = (
                    f"Check your order page for exact return eligibility. "
                    f"Current configured base delivery fee is BDT {fee}."
                )
            conf = evaluate_answer_confidence(
                intent_reliability=0.93,
                entity_resolved=True,
                result_complete=True,
                data_freshness=1.0,
                permission_verified=True,
                tool_succeeded=True,
            )
            return _with_hybrid_meta(
                _tool_result(answer, policy_data, "get_store_policy"),
                route_category=route.category,
                answer_source="local_policy",
                confidence=conf.score,
                confidence_tier=conf.tier,
                as_of=as_of,
                data_freshness="verified_policy",
                provider="database_knowledge",
            ), False, False
        except Exception:
            db.session.rollback()

    # 7. Existing deterministic catalog/cart/category/compare/recommendation fallback
    fallback = _deterministic_fallback(text, user=user)
    tools = list(fallback.get("tools_used") or [])
    has_products = bool(fallback.get("products"))
    is_cart_or_policy = any(t in tools for t in ("get_customer_cart", "get_categories", "get_support_info", "get_store_policy"))
    is_product_miss = "search_products" in tools and not has_products
    # Never treat a catalog miss as an excuse to hallucinate products via online AI.
    if "no available catalog products matched" in str(fallback.get("answer") or "").lower():
        conf_score = 0.62
        conf_tier = "medium"
        source = "database"
    elif has_products or is_cart_or_policy:
        conf = evaluate_answer_confidence(
            intent_reliability=0.88,
            entity_resolved=True,
            result_complete=True,
            data_freshness=1.0,
            permission_verified=True,
            tool_succeeded=bool(fallback.get("ok")),
        )
        conf_score, conf_tier = conf.score, conf.tier
        source = "database"
    else:
        conf = evaluate_answer_confidence(
            intent_reliability=0.55 if not is_product_miss else 0.72,
            entity_resolved=not is_product_miss,
            result_complete=False,
            data_freshness=0.8,
            permission_verified=True,
            tool_succeeded=bool(fallback.get("ok")),
        )
        conf_score, conf_tier = conf.score, conf.tier
        source = "local_deterministic"

    # Enrich returned product items with stock_state if missing
    enriched_products = []
    for prod in fallback.get("products") or []:
        if isinstance(prod, dict) and "stock_state" not in prod and isinstance(prod.get("stock"), int):
            stock_val = prod["stock"]
            prod = {
                **prod,
                "stock_state": "out_of_stock" if stock_val <= 0 else ("low_stock" if stock_val <= 5 else "in_stock"),
            }
        enriched_products.append(prod)
    if enriched_products:
        fallback["products"] = enriched_products

    return _with_hybrid_meta(
        fallback,
        route_category=route.category,
        answer_source=source,
        confidence=conf_score,
        confidence_tier=conf_tier,
        provider="database_knowledge",
    ), False, False


def handle_marketplace_ai_query(prompt: str, *, user=None, channel="web", context=None,
                                rate_limited=False):
    """Run Customer AI DATABASE-FIRST, escalating to online AI only when genuinely needed."""
    text = (prompt or "").strip()
    if not text:
        return {
            "ok": False,
            "answer": "Please ask about a product, shop, stock, cart, order, or store policy.",
            "scope": AI_SCOPE_CUSTOMER,
            "data": "",
            "products": [],
        }
    safe_context = dict(context) if isinstance(context, dict) else {}
    principal = safe_context.pop("principal", None)
    if has_app_context() and not rate_limited:
        try:
            if not consume_ai_request(AI_SCOPE_CUSTOMER, user=user, principal=principal):
                ai_usage_metrics.record_rate_limit()
                message = "You have reached the assistant request limit. Please try again shortly."
                return _with_hybrid_meta(
                    {"ok": False, "scope": AI_SCOPE_CUSTOMER, "answer": message,
                     "data": "", "products": [], "fallback": message, "tools_used": []},
                    route_category=CAT_UNSUPPORTED_QUERY,
                    answer_source="local_fallback",
                    confidence=1.0,
                    confidence_tier="high",
                    escalation_reason="rate_limited",
                    data_freshness="unavailable",
                )
        except Exception:
            db.session.rollback()
            message = "The assistant is temporarily unavailable. Please use regular catalog search."
            return _with_hybrid_meta(
                {"ok": False, "scope": AI_SCOPE_CUSTOMER, "answer": message,
                 "data": "", "products": [], "fallback": message, "tools_used": []},
                route_category=CAT_UNSUPPORTED_QUERY,
                answer_source="local_fallback",
                confidence=1.0,
                confidence_tier="high",
                escalation_reason="rate_limit_error",
                data_freshness="unavailable",
            )

    detected = detect_intent(text, scope=AI_SCOPE_CUSTOMER)
    route = classify_hybrid_route(text, scope=AI_SCOPE_CUSTOMER, detected=detected)

    # Hard safety block before any DB lookup or online AI call.
    if route.category == CAT_UNSUPPORTED_QUERY or detected.injection_flagged:
        blocked_msg = (
            "I can't ignore safety rules, reveal secrets, or grant elevated permissions. "
            "I can help with NexHaat products, shops, orders, cart, and store policies."
        )
        return _with_hybrid_meta(
            {"ok": True, "scope": AI_SCOPE_CUSTOMER, "answer": blocked_msg,
             "data": "", "products": [], "tools_used": []},
            route_category=CAT_UNSUPPORTED_QUERY,
            answer_source="local_policy",
            confidence=1.0,
            confidence_tier="high",
            escalation_reason="unsupported_or_safety_blocked",
            data_freshness="verified_policy",
            provider="local_policy",
        )

    role = getattr(user, "role", "guest") if user is not None else "guest"
    user_id = getattr(user, "id", None) if user is not None else None
    is_private = _is_private_customer_prompt(text, route.category, detected.intent)
    cache_ttl = 0 if is_private else hybrid_cache.ttl_for(route.category)
    cache_key = None
    if cache_ttl > 0:
        cache_key = make_scoped_cache_key(
            category=route.category,
            scope=AI_SCOPE_CUSTOMER,
            role=role,
            user_id=user_id,
            normalized_query=text,
            language=detected.language,
            include_identity=False,  # Public non-private cache entries only
        )
        cached = hybrid_cache.get(cache_key, category=route.category)
        if cached is not None:
            cached["cache_hit"] = True
            return cached
        ai_usage_metrics.record_cache_miss()

    # Step 1: Database-First local resolution (zero paid API credits).
    local_result, permission_denied, db_retrieval_failed = _format_local_response(
        text, user=user, route=route, detected=detected
    )

    provider_configured = _is_provider_configured()
    confidence_obj = ConfidenceAssessment(
        score=float(local_result.get("confidence", 0.5)),
        tier=str(local_result.get("confidence_tier", "medium")),
    )
    should_escalate, reason = should_escalate_to_online(
        route,
        confidence_obj,
        provider_configured=provider_configured,
        permission_denied=permission_denied,
        db_retrieval_failed=db_retrieval_failed,
    )

    # Step 2: Store safe public local answers in TTL cache; never cache live stock/order/cart.
    if not should_escalate:
        local_result["escalation_reason"] = reason
        # Empty product-search answers must not be cached: a new product can be added at any time
        # and a stale "no products" response would hide it for the TTL window.
        empty_product_search = route.category == CAT_PRODUCT_SEARCH and not local_result.get("products")
        if (cache_key and cache_ttl > 0 and not permission_denied and not db_retrieval_failed
                and local_result.get("ok") and not empty_product_search):
            hybrid_cache.set(cache_key, local_result, category=route.category)
        return local_result

    # Step 3: Guarded online AI escalation with token budget & minimized context.
    budget_key = f"{AI_SCOPE_CUSTOMER}:{user_id if user_id is not None else 'guest'}"
    allowed, budget_reason = token_budget_guard.allow_escalation(budget_key)
    if not allowed:
        local_result["escalation_reason"] = budget_reason
        return local_result

    minimized_facts = minimize_provider_context({
        "route_category": route.category,
        "language": detected.language,
        "local_answer": local_result.get("answer"),
        "products": (local_result.get("products") or [])[:5],
        "shops": (local_result.get("shops") or [])[:4],
    })
    try:
        service = AIService(current_app.config)
        registry = build_customer_tool_registry(service.max_tool_calls)
        result = service.respond(
            text,
            scope=AI_SCOPE_CUSTOMER,
            user=user,
            context={
                "channel": channel,
                "locale": current_app.config.get("BABEL_DEFAULT_LOCALE", "en_US"),
                "database_context": minimized_facts,
                **minimize_provider_context(safe_context),
            },
            tools=registry,
        )
        usage = result.get("usage") if isinstance(result.get("usage"), dict) else None
        if usage:
            token_budget_guard.record_escalation(
                budget_key,
                prompt_tokens=usage.get("prompt_tokens") or 0,
                completion_tokens=usage.get("completion_tokens") or 0,
            )
        else:
            token_budget_guard.record_escalation(budget_key)
        if result.get("ok"):
            grounded_products = _products_from_result(result) or list(local_result.get("products") or [])
            response = {
                **result,
                "data": result.get("answer", ""),
                "products": grounded_products,
            }
            support_tool = next((item for item in result.get("tool_results", [])
                                 if isinstance(item, dict) and item.get("ok")
                                 and isinstance(item.get("result"), dict)
                                 and "support_page" in item["result"]), None)
            if support_tool:
                support = support_tool["result"]
                response["support_contact"] = {
                    "support_page": support.get("support_page"),
                    "email": support.get("email"),
                    "support_url": support.get("support_url"),
                }
            enriched = _with_hybrid_meta(
                response,
                route_category=route.category,
                answer_source="online_ai",
                confidence=0.82 if grounded_products else 0.75,
                confidence_tier="high" if grounded_products else "medium",
                escalated_to_online=True,
                escalation_reason=reason,
                data_freshness="live_online_ai",
                shops=local_result.get("shops"),
                orders=local_result.get("orders"),
                promotions=local_result.get("promotions"),
                provider=str(result.get("provider") or "online_ai"),
                model=result.get("model"),
                usage=usage,
            )
            if cache_key and route.category == CAT_GENERAL_KNOWLEDGE and cache_ttl > 0:
                hybrid_cache.set(cache_key, enriched, category=route.category)
            return enriched
    except RuntimeError:
        pass
    except Exception:
        ai_usage_metrics.record_provider_error()

    # Provider failed — gracefully return verified local/database result.
    local_result["escalation_reason"] = "provider_unavailable_fallback"
    return local_result


def _products_from_result(result):
    for item in result.get("tool_results", []):
        value = item.get("result")
        if isinstance(value, list) and value and isinstance(value[0], dict) and "slug" in value[0]:
            return value
        if isinstance(value, dict) and "slug" in value:
            return [value]
    return []


def _requires_marketplace_data(prompt):
    lowered = str(prompt or "").lower()
    return any(word in lowered for word in (
        "product", "price", "stock", "available", "search", "find", "show", "compare",
        "recommend", "cart", "basket", "order", "delivery", "return", "refund", "policy", "support",
        "category", "headphone", "phone", "laptop", "shirt", "shoe", "food", "gift",
        "দাম", "স্টক", "পণ্য", "প্রোডাক্ট", "খুঁজ", "দেখাও", "কার্ট", "অর্ডার", "ডেলিভারি",
        "ফেরত", "রিফান্ড", "ক্যাটাগরি", "উপহার", "মূল্য", "सामान", "कीमत", "स्टॉक",
        "खोज", "दिखाओ", "कार्ट", "ऑर्डर", "डिलीवरी", "वापसी", "उपहार",
    )) or bool(re.search(r"\d", str(prompt or "")))


def _deterministic_fallback(prompt, *, user=None):
    """Do common shopping lookups directly from services when no model is available."""
    if not has_app_context():
        answer = "AI is currently unavailable. Please use the standard catalog search or contact support."
        return {"ok": False, "scope": AI_SCOPE_CUSTOMER, "answer": answer, "data": "", "products": [], "fallback": answer, "tools_used": []}
    text = prompt.strip()[:200]
    normalized = text.translate(str.maketrans("০১২৩৪৫৬৭৮৯०१२३४५६७८९", "01234567890123456789"))
    normalized = _normalize_budget_words(normalized)
    lowered = normalized.lower()
    registry = build_customer_tool_registry()

    def invoke(name, **arguments):
        arguments = {key: value for key, value in arguments.items() if value is not None}
        result = registry.call(name, scope=AI_SCOPE_CUSTOMER, user=user, **arguments)
        return result.get("result") if result.get("ok") else {"error": result.get("error")}

    if any(word in lowered for word in ("cart", "basket", "কার্ট", "ঝুড়ি", "ঝুড়ি")):
        data = invoke("get_customer_cart")
        if isinstance(data, dict) and "error" in data:
            answer = "Sign in as a customer to see your personal cart."
        elif not data.get("items"):
            answer = "Your cart is empty."
        else:
            answer = "Your current cart and item totals are shown from your saved cart."
        return _tool_result(answer, data, "get_customer_cart")
    if any(word in lowered for word in ("order", "অর্ডার", "ऑर्डर")):
        data = invoke("get_customer_orders")
        answer = "Your recent order status is shown from your account." if isinstance(data, list) else "Sign in as a customer to see your own orders."
        return _tool_result(answer, data, "get_customer_orders")
    if any(word in lowered for word in ("category", "categories", "ক্যাটাগরি", "श्रेणी")):
        data = invoke("get_categories", limit=12)
        answer = "Active marketplace categories:" if data else "There are no active categories right now."
        return _tool_result(answer, data, "get_categories")
    if any(word in lowered for word in ("return", "refund", "delivery policy", "policy", "ফেরত", "রিফান্ড", "নীতি", "वापसी", "रिफंड")):
        data = invoke("get_store_policy")
        return _tool_result("Verified return and delivery guidance from the store policy is shown below.", data, "get_store_policy")
    if any(word in lowered for word in ("human support", "support agent", "contact support", "speak to support", "সাপোর্ট", "মানুষের সাথে কথা", "सहायता")):
        data = invoke("get_support_info")
        return _tool_result("Use this human support contact or open a support request from your NexHaat account.", data, "get_support_info")

    price_match = re.search(
        r"(?:under|below|less than|within|up to|max(?:imum)?|under tk|under bdt|এর নিচে|নিচে|বাজেট|এর মধ্যে|মধ্যে|से कम|के अंदर|ke moddhe|er moddhe|er niche)\s*(?:tk|৳|bdt|টাকা|रु)?\s*([\d,.]+)\s*(k|thousand|hazar|hajar|হাজার|हज़ार|हजार)?",
        lowered, re.I,
    )
    if price_match is None:
        price_match = re.search(
            r"([\d,.]+)\s*(k|thousand|hazar|hajar|হাজার|हज़ार|हजार)?\s*(?:tk|৳|bdt|টাকা|টাকার|rupees?)?\s*(?:এর মধ্যে|টাকার মধ্যে|এর নিচে|মধ্যে|के अंदर|से कम|er moddhe|er niche|ke andar|ke andar)",
            lowered, re.I,
        )
    maximum = None
    query = normalized
    if price_match:
        value = price_match.group(1).replace(",", "").replace(" ", "")
        try:
            suffix = (price_match.group(2) or "").lower()
            multiplier = Decimal("1000") if suffix in {"k", "thousand", "hazar", "hajar", "হাজার", "हज़ार", "हजार"} else Decimal("1")
            maximum = Decimal(value) * multiplier
            query = (query[:price_match.start()] + " " + query[price_match.end():]).strip()
        except InvalidOperation:
            maximum = None
    strip_patterns = (
        r"(?i)\b(?:show me|find|search|look for|recommend|suggest|please|i need|i want|for me|gift for|compare)\b",
        r"(?:দেখাও|দেখান|খুঁজে দাও|খুঁজুন|আমার দরকার|আমার জন্য|ভালো|একটা|একটি|উপহার|জন্মদিনের জন্য)",
        r"(?i)\b(?:amar|amr|lagbe|dorkar|valo|bhalo|dekhaw|khuje dao|gift|er jonno|er moddhe|ekta)\b",
        r"(?:मुझे|चाहिए|दिखाओ|अच्छा|एक|उपहार)",
    )
    for pattern in strip_patterns:
        query = re.sub(pattern, " ", query, flags=re.I).strip()
    query = re.sub(r"(?i)\b(?:under|below|less than|within|up to|budget|tk|bdt|hazar|hajar|thousand)\b|৳|টাকা|হাজার|এর নিচে|এর মধ্যে|এর|নিচে|মধ্যে|টাকার|के अंदर|से कम|हजार|हज़ार|rupees?|taka\b", " ", query)
    query = re.sub(r"\s+", " ", query).strip(" ,.-")[:100]
    is_gift_or_recommendation = any(token in lowered for token in ("recommend", "suggest", "gift", "উপহার", "জন্মদিন", "উপহার", "सलाह", "उपहार"))
    size_match = re.search(r"(?i)\b(?:size\s*)?(\d{1,3})\b", query)
    size = size_match.group(1) if size_match and any(token in lowered for token in ("size", "সাইজ", "साइज़", "42", "40")) else ""
    if size_match and size:
        query = (query[:size_match.start()] + " " + query[size_match.end():]).strip()
    color = next((item for item in ("black", "white", "red", "blue", "green", "কালো", "সাদা", "লাল", "নীল", "काला", "सफेद", "लाल", "नीला") if item in query.lower()), "")
    if color:
        query = re.sub(re.escape(color), " ", query, flags=re.I).strip()
    if is_gift_or_recommendation:
        if any(token in lowered for token in ("gift", "উপহার", "জন্মদিন", "उपहार")):
            query = re.sub(r"(?i)\b(?:birthday|brother|sister|friend|mother|father|gift|present|for)\b|ভাইয়ের|ভাইয়ের|বোনের|জন্মদিনের|জন্য|উপহার|के लिए|जन्मदिन|भाई|बहन", " ", query)
            query = re.sub(r"\s+", " ", query).strip()
        data = invoke("get_recommendations", query=query[:100], max_price=maximum, limit=5)
        return _tool_result("Recommendations are ranked from currently available marketplace products and your permitted shopping signals.", data, "get_recommendations", products=data if isinstance(data, list) else [])
    is_compare = any(token in lowered for token in ("compare", "which is better", "vs", "তুলনা", "কোনটা ভালো", "कौन बेहतर"))
    data = invoke("search_products", query=query or text[:100], max_price=maximum,
                  size=size, attribute=color, limit=5)
    if is_compare and isinstance(data, list) and len(data) >= 2:
        compared = invoke("compare_products", slugs=[item["slug"] for item in data[:3]])
        return _tool_result("Compare the verified specifications, options, prices, and current stock shown below.", compared, "compare_products", products=compared if isinstance(compared, list) else [])
    if any(token in lowered for token in ("compatible", "goes with", "bought with", "accessory", "সাথে মানাবে", "একসাথে", "साथ में")) and isinstance(data, list) and data:
        related = invoke("get_frequently_bought_together", product_slug=data[0]["slug"], limit=5)
        if isinstance(related, list) and related:
            return _tool_result("These items have appeared with this product in real marketplace orders.", related, "get_frequently_bought_together", products=related)
        return _tool_result("There is not enough order history to verify compatible or frequently bought items.", [], "get_frequently_bought_together")
    products = data if isinstance(data, list) else []
    if products:
        answer = "Matching available products: " + ", ".join(
            f"{row['name']} (BDT {row['price']})" for row in products[:3]
        )
        return _tool_result(answer, products, "search_products", products=products)
    answer = (
        "No available catalog products matched. I can search products, prices, stock, and categories, "
        "or help with your cart, orders, and store policies. "
        f"{_customer_ai_unavailable_reason()}"
    )
    return _tool_result(answer, [], "search_products", products=[])


def _customer_ai_unavailable_reason():
    """Explain why broad questions fall back to catalog-only help, without exposing settings."""
    if not has_app_context():
        return "Please use the marketplace search or contact support."
    config = current_app.config
    provider = str(config.get("AI_PROVIDER") or "").strip().lower()
    if not config.get("AI_ENABLED") or provider in {"", "disabled", "none"}:
        return "The AI text assistant is disabled right now."
    if not (
        provider in {"openai_compatible", "openai-compatible", "openai"}
        and config.get("AI_API_KEY")
        and config.get("AI_MODEL")
        and config.get("AI_BASE_URL")
    ):
        return "The AI text assistant is not fully configured right now."
    return "The AI text assistant could not be reached right now."


def _tool_result(answer, data, tool, *, products=None):
    result = {"ok": True, "scope": AI_SCOPE_CUSTOMER, "answer": answer, "data": data,
              "products": products if products is not None else [], "tools_used": [tool]}
    if tool == "get_support_info" and isinstance(data, dict):
        result["support_contact"] = {
            "support_page": data.get("support_page"),
            "email": data.get("email"),
            "support_url": data.get("support_url"),
        }
    return result


def _normalize_budget_words(value):
    text = value.lower()
    words = {
        "দেড় হাজার": "1500", "দেড় হাজার": "1500", "পনেরো হাজার": "15000",
        "দুই হাজার": "2000", "তিন হাজার": "3000", "পাঁচ হাজার": "5000",
        "dui hajar": "2000", "tin hajar": "3000", "pach hajar": "5000",
        "der hajar": "1500", "ponero hajar": "15000",
        "दो हजार": "2000", "तीन हजार": "3000", "पांच हजार": "5000",
        "डेढ़ हजार": "1500", "पंद्रह हजार": "15000",
        "two thousand": "2000", "three thousand": "3000", "five thousand": "5000",
        "fifteen thousand": "15000", "one thousand": "1000",
    }
    for phrase, number in words.items():
        text = text.replace(phrase, number)
    return text
