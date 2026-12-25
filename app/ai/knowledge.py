"""Database-First Marketplace Knowledge Engine (read-only, role-scoped, live).

Queries ONLY existing NexHaat SQLAlchemy models with parameterized statements,
explicit ownership/role enforcement, batched aggregates (no N+1), and UTC `as_of`
timestamps. Never invents missing fields, stock, prices, or delivery estimates.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from ..extensions import db
from ..models import (
    AppSetting,
    Banner,
    Category,
    Order,
    OrderItem,
    Product,
    PromotionCode,
    Review,
    SellerProfile,
)
from ..repositories.catalog import PURCHASE_STATUSES, active_product_conditions
from ..services.catalog import get_active_categories
from ..services.stores import (
    store_names_for_sellers,
    store_policy_summary,
    store_slug,
)

LOW_STOCK_THRESHOLD = 5
_SQL_LIKE_ESCAPE = re.compile(r"([%_\\])")


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _money(value) -> str:
    return str(Decimal(str(value or 0)).quantize(Decimal("0.01")))


def _escape_like(term: str) -> str:
    return _SQL_LIKE_ESCAPE.sub(r"\\\1", str(term or "").strip()[:100])


def _stock_state(stock: int | None, *, is_available: bool = True) -> str:
    if stock is None:
        return "unknown"
    if not is_available:
        return "unavailable"
    if stock <= 0:
        return "out_of_stock"
    if stock <= LOW_STOCK_THRESHOLD:
        return "low_stock"
    return "in_stock"


def search_products_knowledge(
    *,
    query: str = "",
    min_price: Decimal | None = None,
    max_price: Decimal | None = None,
    category: str = "",
    brand: str = "",
    in_stock_only: bool = True,
    out_of_stock_only: bool = False,
    sort_by: str = "featured",
    limit: int = 8,
) -> dict:
    """Retrieve rich live product intelligence with batched ratings and store names."""
    now = _utc_now()
    bounded_limit = max(1, min(int(limit), 12))
    effective_in_stock = False if out_of_stock_only else in_stock_only
    stmt = (
        select(Product)
        .join(Product.category)
        .options(selectinload(Product.category), selectinload(Product.variants))
        .where(*active_product_conditions())
    )
    if not effective_in_stock:
        stmt = (
            select(Product)
            .join(Product.category)
            .options(selectinload(Product.category), selectinload(Product.variants))
            .where(
                Product.moderation_status == "approved",
                Category.is_active.is_(True),
            )
        )

    clean_q = str(query or "").strip()[:100]
    if clean_q:
        like_term = f"%{_escape_like(clean_q)}%"
        stmt = stmt.where(
            Product.name.ilike(like_term, escape="\\")
            | Product.description.ilike(like_term, escape="\\")
            | Product.brand_name.ilike(like_term, escape="\\")
        )
    if category:
        cat_like = f"%{_escape_like(category)}%"
        stmt = stmt.where(Category.name.ilike(cat_like, escape="\\"))
    if brand:
        brand_like = f"%{_escape_like(brand)}%"
        stmt = stmt.where(Product.brand_name.ilike(brand_like, escape="\\"))

    effective_price = func.coalesce(Product.discount_price, Product.price)
    if min_price is not None:
        stmt = stmt.where(effective_price >= min_price)
    if max_price is not None:
        stmt = stmt.where(effective_price <= max_price)

    if sort_by == "price_asc":
        stmt = stmt.order_by(effective_price.asc(), Product.id.asc())
    elif sort_by == "price_desc":
        stmt = stmt.order_by(effective_price.desc(), Product.id.desc())
    else:
        stmt = stmt.order_by(Product.is_featured.desc(), Product.updated_at.desc(), Product.id.desc())

    stmt = stmt.limit(bounded_limit * 3)
    rows = list(db.session.scalars(stmt).all())
    if out_of_stock_only:
        rows = [item for item in rows if (item.available_stock <= 0 or not item.is_available)]
    elif effective_in_stock:
        rows = [item for item in rows if item.available_stock > 0]
    rows = rows[:bounded_limit]

    product_ids = [item.id for item in rows]
    seller_ids = [item.seller_id for item in rows if item.seller_id]
    ratings_map: dict[int, tuple[int, float | None]] = {}
    if product_ids:
        rating_rows = db.session.execute(
            select(Review.product_id, func.count(Review.id), func.avg(Review.rating))
            .where(Review.product_id.in_(product_ids), Review.status == "approved")
            .group_by(Review.product_id)
        ).all()
        for pid, cnt, avg_val in rating_rows:
            ratings_map[int(pid)] = (
                int(cnt or 0),
                round(float(avg_val), 1) if avg_val is not None else None,
            )
    store_map = store_names_for_sellers(seller_ids)

    items = []
    for product in rows:
        current_price = product.discount_price if product.discount_price is not None else product.price
        has_discount = product.discount_price is not None and product.price > 0
        discount_pct = (
            int(round(((product.price - product.discount_price) / product.price) * 100))
            if has_discount
            else 0
        )
        stock = product.available_stock
        review_count, avg_rating = ratings_map.get(product.id, (0, None))
        active_variants = [v for v in product.variants if v.is_active]
        items.append({
            "id": product.id,
            "name": product.name,
            "slug": product.slug,
            "category": product.category.name if product.category else None,
            "brand": product.brand_name,
            "shop_name": store_map.get(product.seller_id) if product.seller_id else None,
            "price": _money(current_price),
            "previous_price": _money(product.price) if has_discount else None,
            "discount_percent": discount_pct if has_discount else 0,
            "stock": stock,
            "stock_state": _stock_state(stock, is_available=bool(product.is_available)),
            "available": bool(
                product.is_available
                and product.moderation_status == "approved"
                and stock > 0
                and getattr(product.category, "is_active", True)
            ),
            "image": product.display_image,
            "rating": avg_rating,
            "review_count": review_count,
            "description": (product.description or "")[:220],
            "variants": [
                {
                    "id": v.id,
                    "sku": v.sku,
                    "label": f"{v.option_name}: {v.option_value}",
                    "price": _money(v.price if v.price is not None else current_price),
                    "stock": v.stock_quantity,
                    "stock_state": _stock_state(v.stock_quantity, is_available=bool(v.is_active)),
                    "available": bool(v.is_active and v.stock_quantity > 0),
                }
                for v in active_variants[:12]
            ],
        })

    return {
        "products": items,
        "count": len(items),
        "as_of": now.isoformat(),
        "data_freshness": "live_database",
    }


def resolve_shop_knowledge(query: str = "", *, limit: int = 5) -> dict:
    """Resolve approved, active public stores and their published products (no private PII)."""
    now = _utc_now()
    bounded_limit = max(1, min(int(limit), 10))
    clean_q = str(query or "").strip().lower()[:100]
    cleaned_tokens = [
        tok for tok in re.split(r"[\s,?.!]+", clean_q)
        if len(tok) >= 2 and tok not in {
            "shop", "store", "products", "product", "from", "this", "what", "which",
            "show", "list", "have", "does", "the", "are", "who", "where", "buy", "sells",
            "sell", "can", "for", "with", "find", "ei", "dokane", "dokan",
            "kon", "ache", "dekhaw", "দোকান", "দোকানে", "এই", "কোন", "পণ্য", "আছে", "বিক্রি", "কে",
        }
    ]

    profiles = db.session.scalars(
        select(SellerProfile)
        .options(selectinload(SellerProfile.user))
        .where(SellerProfile.approval_status == "approved")
        .order_by(SellerProfile.id.asc())
        .limit(200)
    ).all()

    active_profiles = [p for p in profiles if p.user is not None and p.user.is_active]
    product_matched_seller_ids: set[int] = set()
    if cleaned_tokens and active_profiles:
        active_seller_ids = [p.user_id for p in active_profiles]
        for tok in cleaned_tokens[:4]:
            like_term = f"%{_escape_like(tok)}%"
            rows = db.session.execute(
                select(Product.seller_id)
                .join(Category, Category.id == Product.category_id)
                .where(
                    Product.seller_id.in_(active_seller_ids),
                    *active_product_conditions(),
                    (
                        Product.name.ilike(like_term, escape="\\")
                        | Product.description.ilike(like_term, escape="\\")
                        | Product.brand_name.ilike(like_term, escape="\\")
                        | Category.name.ilike(like_term, escape="\\")
                    ),
                )
                .distinct()
                .limit(50)
            ).all()
            for (sid,) in rows:
                if sid is not None:
                    product_matched_seller_ids.add(int(sid))

    matched: list[SellerProfile] = []
    for profile in active_profiles:
        name_lower = (profile.store_name or "").lower()
        name_hit = bool(cleaned_tokens and any(tok in name_lower for tok in cleaned_tokens))
        product_hit = profile.user_id in product_matched_seller_ids
        if not cleaned_tokens or name_hit or product_hit:
            matched.append(profile)
        if len(matched) >= bounded_limit:
            break

    seller_ids = [p.user_id for p in matched]
    counts_map: dict[int, int] = {}
    ratings_map: dict[int, tuple[int, float | None]] = {}
    products_by_seller: dict[int, list[dict]] = {sid: [] for sid in seller_ids}

    if seller_ids:
        count_rows = db.session.execute(
            select(Product.seller_id, func.count(Product.id))
            .join(Category, Category.id == Product.category_id)
            .where(Product.seller_id.in_(seller_ids), *active_product_conditions())
            .group_by(Product.seller_id)
        ).all()
        for sid, cnt in count_rows:
            counts_map[int(sid)] = int(cnt or 0)

        rating_rows = db.session.execute(
            select(Product.seller_id, func.count(Review.id), func.avg(Review.rating))
            .join(Review, Review.product_id == Product.id)
            .where(Product.seller_id.in_(seller_ids), Review.status == "approved")
            .group_by(Product.seller_id)
        ).all()
        for sid, cnt, avg_val in rating_rows:
            ratings_map[int(sid)] = (
                int(cnt or 0),
                round(float(avg_val), 1) if avg_val is not None else None,
            )

        listed_products = db.session.scalars(
            select(Product)
            .join(Category, Category.id == Product.category_id)
            .options(selectinload(Product.category))
            .where(Product.seller_id.in_(seller_ids), *active_product_conditions())
            .order_by(Product.is_featured.desc(), Product.updated_at.desc())
            .limit(bounded_limit * 6)
        ).all()
        for prod in listed_products:
            bucket = products_by_seller.get(prod.seller_id)
            if bucket is not None and len(bucket) < 4:
                cur_price = prod.discount_price if prod.discount_price is not None else prod.price
                bucket.append({
                    "id": prod.id,
                    "name": prod.name,
                    "slug": prod.slug,
                    "price": _money(cur_price),
                    "stock": prod.available_stock,
                    "available": bool(prod.available_stock > 0),
                    "category": prod.category.name if prod.category else None,
                    "image": prod.display_image,
                })

    shops = []
    product_cards = []
    for profile in matched:
        sid = profile.user_id
        review_count, avg_rating = ratings_map.get(sid, (0, None))
        sample_products = products_by_seller.get(sid, [])
        product_cards.extend(sample_products)
        shops.append({
            "store_name": profile.store_name,
            "slug": store_slug(profile.store_name),
            "status": "approved",
            "product_count": counts_map.get(sid, 0),
            "rating": avg_rating,
            "review_count": review_count,
            "products": sample_products,
        })

    return {
        "shops": shops,
        "products": product_cards[:8],
        "count": len(shops),
        "as_of": now.isoformat(),
        "data_freshness": "live_database",
    }


def get_stock_intelligence(user=None, *, query: str = "", limit: int = 12) -> dict:
    """Return authorized live stock intelligence.

    Strictly role-scoped:
    - Guest/Customer: denied for private low-stock/inventory management listings.
    - Approved Seller: strictly their own products (`Product.seller_id == user.id`).
    - Admin / Super Admin: marketplace-wide inventory snapshot.
    """
    now = _utc_now()
    role = getattr(user, "role", None) if user is not None else None
    if role not in {"seller", "admin", "super_admin"}:
        return {
            "ok": False,
            "permission_denied": True,
            "error": "Low-stock and inventory reports are available only to authorized sellers and administrators.",
            "items": [],
            "as_of": now.isoformat(),
            "data_freshness": "live_database",
        }
    if role == "seller":
        seller_profile = getattr(user, "seller_profile", None)
        if not seller_profile or seller_profile.approval_status != "approved":
            return {
                "ok": False,
                "permission_denied": True,
                "error": "Seller approval is required to inspect inventory intelligence.",
                "items": [],
                "as_of": now.isoformat(),
                "data_freshness": "live_database",
            }

    stmt = select(Product).options(selectinload(Product.variants), selectinload(Product.category))
    if role == "seller":
        stmt = stmt.where(Product.seller_id == user.id)
    clean_q = str(query or "").strip()[:100]
    if clean_q:
        like_term = f"%{_escape_like(clean_q)}%"
        stmt = stmt.where(Product.name.ilike(like_term, escape="\\"))

    products = list(db.session.scalars(stmt.order_by(Product.updated_at.desc()).limit(300)).all())
    product_ids = [p.id for p in products]

    sold_map: dict[int, int] = {}
    if product_ids:
        sold_rows = db.session.execute(
            select(OrderItem.product_id, func.coalesce(func.sum(OrderItem.quantity), 0))
            .join(Order, Order.id == OrderItem.order_id)
            .where(OrderItem.product_id.in_(product_ids), Order.status.in_(PURCHASE_STATUSES))
            .group_by(OrderItem.product_id)
        ).all()
        sold_map = {int(pid): int(qty or 0) for pid, qty in sold_rows if pid is not None}

    low_stock_items = []
    out_of_stock_items = []
    in_stock_count = 0
    for prod in products:
        stock = prod.available_stock
        state = _stock_state(stock, is_available=bool(prod.is_available))
        row = {
            "id": prod.id,
            "name": prod.name,
            "slug": prod.slug,
            "stock": stock,
            "stock_state": state,
            "sold_units": sold_map.get(prod.id, 0),
            "price": _money(prod.discount_price if prod.discount_price is not None else prod.price),
            "variant_count": len([v for v in prod.variants if v.is_active]),
        }
        if state == "out_of_stock":
            out_of_stock_items.append(row)
        elif state == "low_stock":
            low_stock_items.append(row)
        elif state == "in_stock":
            in_stock_count += 1

    low_stock_items.sort(key=lambda r: (r["stock"], r["name"].lower()))
    out_of_stock_items.sort(key=lambda r: r["name"].lower())
    bounded_limit = max(1, min(int(limit), 25))
    return {
        "ok": True,
        "permission_denied": False,
        "scope_role": role,
        "low_stock_threshold": LOW_STOCK_THRESHOLD,
        "total_products": len(products),
        "in_stock_count": in_stock_count,
        "low_stock_count": len(low_stock_items),
        "out_of_stock_count": len(out_of_stock_items),
        "low_stock_items": low_stock_items[:bounded_limit],
        "out_of_stock_items": out_of_stock_items[:bounded_limit],
        "as_of": now.isoformat(),
        "data_freshness": "live_database",
    }


def get_order_intelligence(user=None, *, order_number: str | None = None, limit: int = 5) -> dict:
    """Return strictly ownership-scoped live order status and event timeline."""
    now = _utc_now()
    if user is None:
        return {
            "ok": False,
            "permission_denied": True,
            "error": "Sign in to check your order status.",
            "orders": [],
            "as_of": now.isoformat(),
            "data_freshness": "live_database",
        }
    role = getattr(user, "role", None)
    stmt = select(Order).options(
        selectinload(Order.items),
        selectinload(Order.events),
        selectinload(Order.return_request),
    )
    if role == "customer":
        stmt = stmt.where(Order.user_id == user.id)
    elif role == "seller":
        stmt = stmt.where(Order.seller_id == user.id)
    elif role == "rider":
        stmt = stmt.where(Order.rider_id == user.id)
    elif role in {"admin", "super_admin", "support"}:
        pass
    else:
        return {
            "ok": False,
            "permission_denied": True,
            "error": "Order lookup is not available for this account.",
            "orders": [],
            "as_of": now.isoformat(),
            "data_freshness": "live_database",
        }

    if order_number:
        stmt = stmt.where(Order.order_number == str(order_number).strip().upper()[:40])
    orders = list(
        db.session.scalars(
            stmt.order_by(Order.created_at.desc(), Order.id.desc()).limit(max(1, min(int(limit), 10)))
        ).all()
    )
    serialized = []
    for order in orders:
        latest_event = order.events[-1] if order.events else None
        serialized.append({
            "order_number": order.order_number,
            "status": order.status,
            "delivery_status": order.delivery_status,
            "total": _money(order.total),
            "delivery_fee": _money(order.delivery_fee),
            "payment_method": order.payment_method,
            "created_at": order.created_at.isoformat() if order.created_at else None,
            "delivered_at": order.delivered_at.isoformat() if order.delivered_at else None,
            "return_status": order.return_request.status if order.return_request else None,
            "latest_event": (
                {
                    "event_type": latest_event.event_type,
                    "description": latest_event.description,
                    "created_at": latest_event.created_at.isoformat() if latest_event.created_at else None,
                }
                if latest_event is not None
                else None
            ),
            "item_count": sum(int(item.quantity or 0) for item in order.items),
        })
    return {
        "ok": True,
        "permission_denied": False,
        "orders": serialized,
        "count": len(serialized),
        "as_of": now.isoformat(),
        "data_freshness": "live_database",
    }


def get_marketplace_promotions(*, limit: int = 8) -> dict:
    """Return currently active public coupon codes and seller deals."""
    now = _utc_now()
    rows = db.session.scalars(
        select(PromotionCode)
        .where(
            PromotionCode.is_active.is_(True),
            PromotionCode.starts_at <= now,
            (PromotionCode.expires_at.is_(None) | (PromotionCode.expires_at > now)),
            (PromotionCode.usage_limit.is_(None) | (PromotionCode.used_count < PromotionCode.usage_limit)),
        )
        .order_by(PromotionCode.expires_at.asc().nulls_last(), PromotionCode.id.desc())
        .limit(max(1, min(int(limit), 12)))
    ).all()
    promotions = [
        {
            "code": p.code,
            "name": p.name,
            "description": (p.description or "")[:180],
            "campaign_type": p.campaign_type,
            "discount_type": p.discount_type,
            "discount_value": _money(p.discount_value),
            "minimum_order_amount": _money(p.minimum_order_amount),
            "expires_at": p.expires_at.isoformat() if p.expires_at else None,
        }
        for p in rows
    ]
    return {
        "promotions": promotions,
        "count": len(promotions),
        "as_of": now.isoformat(),
        "data_freshness": "live_database",
    }


def get_marketplace_announcements(*, limit: int = 5) -> dict:
    """Return active homepage banners/announcements from the database."""
    now = _utc_now()
    rows = Banner.get_active_banners()[: max(1, min(int(limit), 10))]
    return {
        "announcements": [
            {
                "title": b.title,
                "subtitle": b.subtitle,
                "link_type": b.link_type,
                "link_url": b.link_url,
            }
            for b in rows
        ],
        "count": len(rows),
        "as_of": now.isoformat(),
        "data_freshness": "live_database",
    }


def get_marketplace_policy_knowledge() -> dict:
    """Return authoritative marketplace return & delivery policy from AppSetting."""
    now = _utc_now()
    policy = store_policy_summary()
    setting = db.session.scalar(select(AppSetting).order_by(AppSetting.id.desc()))
    return {
        "app_name": setting.app_name if setting else "NexHaat",
        "return_window_days": policy["return_window_days"],
        "delivery_fee": _money(policy["delivery_fee"]),
        "verified_policy": bool(setting and setting.seller_return_window_days),
        "as_of": now.isoformat(),
        "data_freshness": "live_database",
    }


def get_active_categories_knowledge(*, limit: int = 20) -> dict:
    now = _utc_now()
    cats = get_active_categories()[: max(1, min(int(limit), 40))]
    return {
        "categories": [
            {"name": c.name, "slug": c.slug, "description": (c.description or "")[:140]}
            for c in cats
        ],
        "count": len(cats),
        "as_of": now.isoformat(),
        "data_freshness": "live_database",
    }
