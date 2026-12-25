"""Autonomous marketplace action engines (shopping, orders, delivery, support, navigation).

Every money and stock figure comes from the authoritative database and existing
services. Nothing here places an order without an explicit, single-use, unexpired
confirmation token that matches the previewed items and totals.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from flask import url_for
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from ..ai.core.permissions import AI_SCOPE_CUSTOMER
from ..extensions import db
from ..models import (
    CustomerSavedAddress,
    Order,
    Product,
    ProductVariant,
    SupportConversation,
    SupportMessage,
)
from .audit import record_audit
from .cart import reorder_order_items
from .catalog import ranked_search_products
from .checkout import DELIVERY_FEE, CheckoutError, create_checkout_orders
from .mail import queue_order_status
from .order_timeline import latest_tracking, list_order_events
from .payments import PaymentError, cancel_order_with_refund

# ── Status vocabularies ─────────────────────────────────────────────────────
STATUS_AVAILABLE = "AVAILABLE"
STATUS_PARTIALLY_AVAILABLE = "PARTIALLY_AVAILABLE"
STATUS_OUT_OF_STOCK = "OUT_OF_STOCK"
STATUS_PRODUCT_NOT_FOUND = "PRODUCT_NOT_FOUND"
STATUS_VARIANT_UNAVAILABLE = "VARIANT_UNAVAILABLE"
STATUS_SELLER_UNAVAILABLE = "SELLER_UNAVAILABLE"
STATUS_PRICE_CHANGED = "PRICE_CHANGED"
STATUS_REQUIRES_CLARIFICATION = "REQUIRES_CLARIFICATION"

SUPPORT_REQUESTED = "SUPPORT_REQUESTED"
TICKET_CREATED = "TICKET_CREATED"
WAITING_FOR_AGENT = "WAITING_FOR_AGENT"
AGENT_ASSIGNED = "AGENT_ASSIGNED"
CONNECTED = "CONNECTED"
AGENT_UNAVAILABLE = "AGENT_UNAVAILABLE"
SUPPORT_CLOSED = "SUPPORT_CLOSED"

_MAX_LIST_ITEMS = 30
_MAX_ITEM_QUANTITY = 20
_BANGLA_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")

_UNIT_ALIASES = [
    ("kg", ("কেজি", "কিলো", "kilogram", "kilograms", "kilo", "kgs", "kg")),
    ("gram", ("গ্রাম", "grams", "gram", "gm", "g")),
    ("liter", ("লিটার", "লিটের", "litres", "liters", "litre", "liter", "ltr", "l")),
    ("ml", ("মিলি", "milliliter", "millilitre", "ml")),
    ("packet", ("প্যাকেট", "packets", "packet", "packs", "pack", "pkt")),
    ("piece", ("পিস", "pieces", "piece", "pcs", "pc")),
    ("dozen", ("ডজন", "dozen")),
    ("hali", ("হালি",)),
    ("bottle", ("বোতল", "bottles", "bottle")),
    ("bag", ("ব্যাগ", "bags", "bag")),
    ("box", ("বক্স", "boxes", "box")),
    ("carton", ("কার্টন", "cartons", "carton")),
    ("pair", ("জোড়া", "pairs", "pair")),
]
_UNIT_LOOKUP = {alias: canonical for canonical, aliases in _UNIT_ALIASES for alias in aliases}

_FILLER_WORDS = {
    "amar", "আমার", "lagbe", "লাগবে", "chai", "চাই", "need", "needed", "dorkar",
    "দরকার", "kini", "কিনতে", "kinte", "please", "প্লিজ", "ekta", "একটা", "aro",
    "আরও", "list", "লিস্ট", "bazar", "বাজার", "shopping", "order", "অর্ডার", "koro",
    "করো", "den", "দেন", "din", "দিন",
}


class ShoppingListError(ValueError):
    """A safe error for shopping-list parsing or preview failures."""


def _normalize_text(value: str) -> str:
    return str(value or "").translate(_BANGLA_DIGITS)


def _match_unit(token: str) -> str | None:
    return _UNIT_LOOKUP.get(token.strip().lower())


def parse_shopping_list(text: str) -> list[dict]:
    """Parse a Bangla/English/Banglish shopping list into structured items."""
    raw = _normalize_text(text or "").strip()
    if not raw:
        return []
    segments = re.split(r"[\n,;।]+|\band\b|\bevang\b|\bebong\b|\bar\b|এবং|আর", raw)
    quantity_re = re.compile(r"(\d+(?:\.\d+)?)\s*([A-Za-z\u0980-\u09FF]+)?")
    items: list[dict] = []
    for segment in segments:
        segment = segment.strip()
        if not segment:
            continue
        number_match = quantity_re.search(segment)
        quantity = 1.0
        unit = "unit"
        query_text = segment
        if number_match:
            quantity = float(number_match.group(1))
            unit_token = (number_match.group(2) or "").strip()
            matched_unit = _match_unit(unit_token) if unit_token else None
            if matched_unit:
                unit = matched_unit
                query_text = segment.replace(number_match.group(0), " ").strip()
            else:
                # A bare number without a recognised unit still sets quantity.
                query_text = segment.replace(number_match.group(1), " ", 1).strip()
        tokens = [
            token for token in re.split(r"[\s।,;]+", query_text)
            if token and token.lower() not in _FILLER_WORDS
        ]
        query = " ".join(tokens).strip()
        if not query:
            continue
        requested = max(1, min(_MAX_ITEM_QUANTITY, int(quantity + 0.9999)))
        items.append({
            "raw": segment[:200],
            "query": query[:100],
            "quantity": requested,
            "unit": unit,
            "unit_quantity": quantity,
        })
        if len(items) >= _MAX_LIST_ITEMS:
            break
    return items


def _product_text(product: Product) -> str:
    parts = [
        product.name or "",
        product.brand_name or "",
        getattr(product.category, "name", None) or "",
    ]
    parts.extend((translation.name or "") for translation in getattr(product, "translations", None) or [])
    return re.sub(r"[^0-9a-z\u0980-\u09ff]+", " ", " ".join(parts).lower()).strip()


def _exact_name_match(query: str, product: Product) -> bool:
    key = query.strip().casefold()
    names = [product.name or ""]
    names.extend((translation.name or "") for translation in getattr(product, "translations", None) or [])
    return any(name.strip().casefold() == key for name in names)


def _choose_variant(product: Product, query: str) -> ProductVariant | None:
    active = [variant for variant in product.variants if variant.is_active]
    if not active:
        return None
    lowered = query.lower()
    for variant in active:
        label = f"{variant.option_name or ''} {variant.option_value or ''}".lower()
        if (
            label.strip()
            and any(part and part in lowered for part in label.split())
            and variant.stock_quantity > 0
        ):
            return variant
    for variant in active:
        if variant.stock_quantity > 0:
            return variant
    return None


def _display_price(product: Product, variant: ProductVariant | None) -> Decimal:
    if variant is not None and variant.price is not None:
        return Decimal(str(variant.price))
    if product.discount_price is not None:
        return Decimal(str(product.discount_price))
    return Decimal(str(product.price))


def verify_shopping_items(items: list[dict]) -> list[dict]:
    """Resolve each parsed item against authoritative catalog and stock state."""
    verified: list[dict] = []
    for item in items:
        query = item["query"]
        requested = int(item["quantity"])
        candidates = ranked_search_products(query, limit=5)
        if not candidates:
            verified.append({
                **item,
                "status": STATUS_PRODUCT_NOT_FOUND,
                "available_quantity": 0,
                "reason": "No matching product was found.",
            })
            continue
        best = candidates[0]
        if len(candidates) > 1 and not _exact_name_match(query, best):
            verified.append({
                **item,
                "status": STATUS_REQUIRES_CLARIFICATION,
                "available_quantity": 0,
                "reason": "More than one product may match. Please clarify.",
                "candidates": [
                    {"id": prod.id, "name": prod.name, "slug": prod.slug,
                     "price": str(_display_price(prod, None))}
                    for prod in candidates[:3]
                ],
            })
            continue
        active_variants = [variant for variant in best.variants if variant.is_active]
        variant = _choose_variant(best, query)
        if active_variants and variant is None:
            status = STATUS_VARIANT_UNAVAILABLE if any(v.stock_quantity > 0 for v in active_variants) else STATUS_OUT_OF_STOCK
            verified.append({
                **item,
                "status": status,
                "available_quantity": 0,
                "product": {"id": best.id, "name": best.name, "slug": best.slug},
                "reason": "The selected product option is not available.",
            })
            continue
        stock = variant.stock_quantity if variant else best.stock_quantity
        price = _display_price(best, variant)
        base = {
            **item,
            "product": {"id": best.id, "name": best.name, "slug": best.slug,
                        "seller_id": best.seller_id},
            "variant": (
                {"id": variant.id, "label": f"{variant.option_name}: {variant.option_value}",
                 "sku": variant.sku}
                if variant else None
            ),
            "unit_price": str(price),
            "available_quantity": int(max(0, stock)),
        }
        if stock <= 0:
            base.update(status=STATUS_OUT_OF_STOCK, reason="Out of stock.")
        elif stock < requested:
            base.update(
                status=STATUS_PARTIALLY_AVAILABLE,
                reason=f"Only {stock} available of {requested} requested.",
            )
        else:
            base.update(status=STATUS_AVAILABLE, reason=None)
        verified.append(base)
    return verified


def build_order_preview(verified: list[dict]) -> dict:
    """Build a preview from verified items using the shared flat delivery fee."""
    orderable: list[dict] = []
    blocked: list[dict] = []
    subtotal = Decimal("0.00")
    seller_ids: set[int | None] = set()
    for item in verified:
        if item["status"] != STATUS_AVAILABLE or not item.get("product"):
            blocked.append({
                "query": item["query"],
                "status": item["status"],
                "reason": item.get("reason"),
                "requested_quantity": item["quantity"],
                "available_quantity": item.get("available_quantity", 0),
            })
            continue
        quantity = int(item["quantity"])
        price = Decimal(item["unit_price"])
        line_total = price * quantity
        subtotal += line_total
        seller_ids.add(item["product"]["seller_id"])
        orderable.append({
            "query": item["query"],
            "product_id": item["product"]["id"],
            "product_name": item["product"]["name"],
            "variant_id": (item["variant"] or {}).get("id"),
            "variant_label": (item["variant"] or {}).get("label"),
            "quantity": quantity,
            "unit": item.get("unit"),
            "unit_price": f"{price:.2f}",
            "subtotal": f"{line_total:.2f}",
            "seller_id": item["product"]["seller_id"],
        })
    seller_count = len({sid for sid in seller_ids if sid is not None}) or (1 if orderable else 0)
    delivery_fee = DELIVERY_FEE * seller_count
    total = subtotal + delivery_fee
    return {
        "items": orderable,
        "unavailable": blocked,
        "seller_count": seller_count,
        "separate_orders": seller_count > 1,
        "subtotal": f"{subtotal:.2f}",
        "delivery_fee": f"{delivery_fee:.2f}",
        "total": f"{total:.2f}",
        "currency": "BDT",
        "item_count": len(orderable),
    }


def _fingerprint(preview: dict) -> str:
    canonical = {
        "items": [
            (item["product_id"], item["variant_id"], item["quantity"],
             item["unit_price"], item["seller_id"])
            for item in preview["items"]
        ],
        "subtotal": preview["subtotal"],
        "delivery_fee": preview["delivery_fee"],
        "total": preview["total"],
    }
    return hashlib.sha256(
        json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def _saved_address_defaults(user, address_id: int) -> dict:
    row = db.session.scalar(
        select(CustomerSavedAddress).where(
            CustomerSavedAddress.id == address_id,
            CustomerSavedAddress.user_id == user.id,
        )
    )
    if row is None:
        raise ShoppingListError("Address not found.")
    from .addresses import format_address

    return {
        "customer_name": row.full_name,
        "phone": row.phone,
        "address": format_address(row),
        "city": row.district or row.division or "",
    }


def create_bulk_order_action(
    user,
    text: str,
    *,
    address_id: int | None = None,
    customer_name: str = "",
    phone: str = "",
    address: str = "",
    city: str = "",
    payment_method: str = "cod",
) -> dict:
    """Parse + verify + preview a shopping list and create a pending confirmation."""
    if user is None or getattr(user, "role", None) != "customer":
        return {"ok": False, "code": "FORBIDDEN", "message": "Sign in as a customer to order."}
    parsed = parse_shopping_list(text)
    if not parsed:
        return {"ok": False, "code": "EMPTY_LIST", "message": "I could not find any items in that list."}
    verified = verify_shopping_items(parsed)
    preview = build_order_preview(verified)
    if not preview["items"]:
        return {
            "ok": False,
            "code": "NOTHING_AVAILABLE",
            "message": "None of the requested products are currently available to order.",
            "verified": verified,
            "preview": preview,
        }
    address_defaults = {
        "customer_name": customer_name, "phone": phone, "address": address, "city": city,
    }
    if address_id is not None:
        try:
            address_defaults = _saved_address_defaults(user, address_id)
        except ShoppingListError as error:
            return {
                "ok": False,
                "code": "ADDRESS_NOT_FOUND",
                "message": "The selected delivery address is not available.",
            }
    elif not (customer_name.strip() and phone.strip() and address.strip()):
        return {
            "ok": True,
            "requires_address": True,
            "verified": verified,
            "preview": preview,
            "message": "Choose a delivery address before confirming this order.",
        }
    if payment_method not in {"cod", "sslcommerz"}:
        return {"ok": False, "code": "INVALID_PAYMENT", "message": "Choose a supported payment method."}

    from ..ai.core.orchestrator import create_pending_action

    payload = {
        "items": preview["items"],
        "preview": preview,
        "fingerprint": _fingerprint(preview),
        "customer_name": address_defaults["customer_name"],
        "phone": address_defaults["phone"],
        "address": address_defaults["address"],
        "city": address_defaults["city"],
        "payment_method": payment_method,
    }
    summary = (
        f"Place order for {preview['item_count']} item(s), total BDT {preview['total']}"
        + (" (separate orders per seller)" if preview["separate_orders"] else "")
    )
    pending_action = create_pending_action(
        user,
        scope=AI_SCOPE_CUSTOMER,
        action_type="bulk_order_confirm",
        summary=summary,
        payload=payload,
    )
    return {
        "ok": True,
        "requires_address": False,
        "verified": verified,
        "preview": preview,
        "pending_action": pending_action,
        "message": summary + ". Confirm to place this order.",
    }


def execute_bulk_order(user, payload: dict) -> dict:
    """Re-validate a stored preview and place the order through checkout service."""
    if user is None or getattr(user, "role", None) != "customer":
        raise PermissionError("Orders are only available to customers.")
    items = payload.get("items") or []
    preview = payload.get("preview") or {}
    if not items:
        raise ValueError("The order preview has no items.")
    rows = []
    subtotal = Decimal("0.00")
    recomputed = []
    for item in items:
        product = db.session.scalar(
            select(Product)
            .options(selectinload(Product.category), selectinload(Product.variants))
            .where(Product.id == int(item["product_id"]))
        )
        if (
            product is None
            or not product.is_available
            or product.moderation_status != "approved"
            or not product.category.is_active
        ):
            return {
                "ok": False,
                "code": STATUS_PRICE_CHANGED,
                "message": "A product in your preview is no longer available. Please ask for a fresh preview.",
            }
        variant = None
        if item.get("variant_id"):
            variant = db.session.get(ProductVariant, int(item["variant_id"]))
            if variant is None or variant.product_id != product.id or not variant.is_active:
                return {
                    "ok": False,
                    "code": STATUS_VARIANT_UNAVAILABLE,
                    "message": "A product option in your preview is no longer available.",
                }
        quantity = int(item["quantity"])
        stock = variant.stock_quantity if variant else product.stock_quantity
        if stock < quantity:
            return {
                "ok": False,
                "code": "PREVIEW_CHANGED",
                "message": "Stock changed since the preview. Please ask for a fresh preview.",
            }
        price = _display_price(product, variant)
        if f"{price:.2f}" != str(item["unit_price"]):
            return {
                "ok": False,
                "code": STATUS_PRICE_CHANGED,
                "message": "A price changed since the preview. Please review a fresh preview.",
            }
        line_total = price * quantity
        subtotal += line_total
        recomputed.append((product.id, variant.id if variant else None, quantity,
                           f"{price:.2f}", product.seller_id))
        rows.append({
            "product": product,
            "variant_id": variant.id if variant else None,
            "quantity": quantity,
            "price": price,
            "subtotal": line_total,
            "seller_id": product.seller_id,
            "variant_label": f"{variant.option_name}: {variant.option_value}" if variant else None,
            "sku_snapshot": variant.sku if variant else None,
        })
    recomputed_fingerprint = _fingerprint({
        "items": [
            {
                "product_id": pid, "variant_id": vid, "quantity": qty,
                "unit_price": price, "seller_id": seller_id,
            }
            for pid, vid, qty, price, seller_id in recomputed
        ],
        "subtotal": preview.get("subtotal"),
        "delivery_fee": preview.get("delivery_fee"),
        "total": preview.get("total"),
    })
    if recomputed_fingerprint != payload.get("fingerprint"):
        return {
            "ok": False,
            "code": "PREVIEW_CHANGED",
            "message": "The order changed since the preview. Please ask for a fresh preview.",
        }
    if f"{subtotal:.2f}" != str(preview.get("subtotal")):
        return {
            "ok": False,
            "code": "PREVIEW_CHANGED",
            "message": "The subtotal changed since the preview.",
        }
    payment_method = str(payload.get("payment_method") or "cod").lower()
    try:
        orders = create_checkout_orders(
            user,
            rows,
            name=str(payload.get("customer_name") or "").strip(),
            phone=str(payload.get("phone") or "").strip(),
            address=str(payload.get("address") or "").strip(),
            city=str(payload.get("city") or "").strip(),
            email=user.email,
            payment_method=payment_method,
        )
    except CheckoutError as error:
        db.session.rollback()
        return {
            "ok": False,
            "code": "ORDER_REJECTED",
            "message": "We could not place the order. Please review your details and try again.",
        }

    order_summaries = [
        {
            "order_number": order.order_number,
            "status": order.status,
            "payment_method": order.payment_method,
            "total": f"{Decimal(str(order.total)):.2f}",
            "seller_id": order.seller_id,
            "item_count": len(order.items),
        }
        for order in orders
    ]
    result = {"ok": True, "orders": order_summaries}
    if payment_method == "sslcommerz" and orders and orders[0].payment:
        payment = orders[0].payment
        result["payment_status"] = payment.status
        result["checkout_group"] = payment.checkout_group
        result["message"] = (
            "Orders created and awaiting online payment. Complete payment to confirm them."
        )
    else:
        result["message"] = (
            f"Order placed: {', '.join(order.order_number for order in orders)}."
        )
    return result


# ── Order management ────────────────────────────────────────────────────────
def list_customer_orders(user, *, status: str | None = None, limit: int = 20) -> list[dict]:
    if user is None or getattr(user, "role", None) != "customer":
        return []
    stmt = select(Order).where(Order.user_id == user.id)
    if status in {"pending", "confirmed", "preparing", "delivered", "cancelled", "declined", "returned"}:
        stmt = stmt.where(Order.status == status)
    orders = db.session.scalars(
        stmt.order_by(Order.created_at.desc(), Order.id.desc()).limit(max(1, min(limit, 50)))
    ).all()
    return [
        {
            "order_number": order.order_number,
            "status": order.status,
            "delivery_status": order.delivery_status,
            "total": f"{Decimal(str(order.total)):.2f}",
            "created_at": order.created_at.isoformat() if order.created_at else None,
        }
        for order in orders
    ]


def _owned_order(user, order_number: str) -> Order | None:
    if user is None or getattr(user, "role", None) != "customer":
        return None
    return db.session.scalar(
        select(Order)
        .options(selectinload(Order.items), selectinload(Order.payment))
        .where(Order.order_number == str(order_number).strip(), Order.user_id == user.id)
    )


def get_customer_order(user, order_number: str) -> dict:
    order = _owned_order(user, order_number)
    if order is None:
        return {"ok": False, "code": "NOT_FOUND", "message": "Order not found."}
    return {
        "ok": True,
        "order": {
            "order_number": order.order_number,
            "status": order.status,
            "delivery_status": order.delivery_status,
            "total": f"{Decimal(str(order.total)):.2f}",
            "delivery_fee": f"{Decimal(str(order.delivery_fee)):.2f}",
            "payment_method": order.payment_method,
            "items": [
                {"product": item.product_name, "quantity": item.quantity,
                 "subtotal": f"{Decimal(str(item.subtotal)):.2f}"}
                for item in order.items
            ],
        },
    }


def cancel_eligibility(order: Order) -> dict:
    if order is None:
        return {"eligible": False, "reason": "Order not found."}
    if order.status in {"cancelled", "declined"}:
        return {"eligible": False, "reason": "This order is already cancelled."}
    if order.status in {"preparing", "delivered", "returned"}:
        return {
            "eligible": False,
            "reason": "The seller has already started preparing or delivered this order.",
        }
    if order.delivery_status in {"picked_up", "out_for_delivery", "delivered"}:
        return {"eligible": False, "reason": "Delivery has already started."}
    if order.status in {"pending", "confirmed"}:
        return {"eligible": True, "reason": None}
    return {"eligible": False, "reason": "This order can no longer be cancelled."}


def cancel_customer_order(user, order_number: str, *, reason: str | None = None) -> dict:
    order = _owned_order(user, order_number)
    if order is None:
        return {"ok": False, "code": "NOT_FOUND", "message": "Order not found."}
    eligibility = cancel_eligibility(order)
    if not eligibility["eligible"]:
        return {"ok": False, "code": "NOT_ELIGIBLE", "message": eligibility["reason"]}
    try:
        cancel_order_with_refund(
            order, actor=user, reason=(reason or "Customer cancelled from assistant")[:255]
        )
    except PaymentError as error:
        db.session.rollback()
        return {
            "ok": False,
            "code": "CANCELLATION_REJECTED",
            "message": "We could not cancel this order at the moment. Please try again.",
        }
    db.session.commit()
    record_audit("order.cancel", actor=user, target_type="order", target_id=order.id)
    queue_order_status(order)
    return {
        "ok": True,
        "order_number": order.order_number,
        "status": order.status,
        "message": f"Order {order.order_number} cancelled.",
    }


def reorder_customer_order(user, order_number: str) -> dict:
    order = _owned_order(user, order_number)
    if order is None:
        return {"ok": False, "code": "NOT_FOUND", "message": "Order not found."}
    added, skipped = reorder_order_items(user.id, order)
    return {
        "ok": True,
        "added": added,
        "skipped": skipped,
        "message": "Items re-added to your cart at current prices. Review and checkout to confirm.",
    }


# ── Delivery intelligence ───────────────────────────────────────────────────
def track_delivery(user, order_number: str) -> dict:
    if user is None:
        return {"ok": False, "code": "UNAUTHENTICATED", "message": "Sign in to track a delivery."}
    order = db.session.scalar(
        select(Order).where(Order.order_number == str(order_number).strip())
    )
    if order is None:
        return {"ok": False, "code": "NOT_FOUND", "message": "Order not found."}
    role = getattr(user, "role", None)
    authorized = (
        order.user_id == user.id
        or order.rider_id == user.id
        or role in {"admin", "super_admin", "support"}
    )
    if not authorized:
        return {"ok": False, "code": "NOT_FOUND", "message": "Order not found."}
    tracking = latest_tracking(order.id)
    rider_name = None
    if order.rider_id:
        rider = getattr(order, "rider", None)
        profile = getattr(rider, "rider_profile", None) if rider is not None else None
        rider_name = profile.full_name if profile is not None else None
    events = [
        {
            "event_type": event.event_type,
            "status": event.new_status,
            "description": event.description,
            "tracking_reference": event.tracking_reference,
            "carrier": event.carrier,
            "estimated_delivery_at": (
                event.estimated_delivery_at.isoformat() if event.estimated_delivery_at else None
            ),
            "created_at": event.created_at.isoformat() if event.created_at else None,
        }
        for event in list_order_events(order.id)
    ]
    return {
        "ok": True,
        "order_number": order.order_number,
        "status": order.status,
        "delivery_status": order.delivery_status,
        "rider_assigned": bool(order.rider_id),
        "rider_name": rider_name,
        "tracking": {
            "carrier": tracking.carrier if tracking else None,
            "reference": tracking.tracking_reference if tracking else None,
            "estimated_delivery_at": (
                tracking.estimated_delivery_at.isoformat()
                if tracking and tracking.estimated_delivery_at else None
            ),
        } if tracking else None,
        "events": events,
        "message": "This is the live delivery record. No location is predicted or invented.",
    }


# ── Human support handoff ───────────────────────────────────────────────────
def request_human_support(
    user, issue: str, *, category: str = "other", order_number: str | None = None
) -> dict:
    if user is None or getattr(user, "role", None) != "customer":
        return {"ok": False, "code": "FORBIDDEN", "message": "Sign in as a customer for support."}
    body = str(issue or "").strip()[:5000]
    if not body:
        return {"ok": False, "code": "VALIDATION_ERROR", "message": "Describe the issue to send to support."}
    if category not in {"order", "delivery", "returns", "account", "product", "other"}:
        category = "other"
    subject = (
        f"Help with order {order_number}" if order_number
        else f"Support request: {body[:90]}"
    )[:160]
    now = datetime.now(UTC)
    cutoff = now - timedelta(seconds=60)
    recent = db.session.scalars(
        select(SupportConversation)
        .options(selectinload(SupportConversation.messages))
        .where(
            SupportConversation.user_id == user.id,
            SupportConversation.subject == subject,
            SupportConversation.category == category,
            SupportConversation.status == "open",
        )
        .order_by(SupportConversation.created_at.desc())
        .limit(3)
    ).all()
    for case in recent:
        created = case.created_at
        if created is not None and created.tzinfo is None:
            created = created.replace(tzinfo=UTC)
        first = case.messages[0] if case.messages else None
        if created and created >= cutoff and first is not None and first.body == body:
            return {
                "ok": True,
                "status": TICKET_CREATED,
                "queue_status": WAITING_FOR_AGENT,
                "ticket_id": case.id,
                "ticket_number": f"NH-SUP-{case.id:04d}",
                "agent_available": False,
                "live_chat": False,
                "channel": "asynchronous_ticket",
                "message": "Your support ticket is queued for a human agent.",
            }
    case = SupportConversation(
        user_id=user.id, subject=subject, category=category, status="open",
        created_at=now, updated_at=now,
    )
    case.messages.append(
        SupportMessage(sender_user_id=user.id, sender_role="customer", body=body, created_at=now)
    )
    db.session.add(case)
    db.session.commit()
    return {
        "ok": True,
        "status": TICKET_CREATED,
        "queue_status": WAITING_FOR_AGENT,
        "ticket_id": case.id,
        "ticket_number": f"NH-SUP-{case.id:04d}",
        "agent_available": False,
        "live_chat": False,
        "channel": "asynchronous_ticket",
        "message": (
            "A live human agent is not available right now. Your ticket is queued and "
            "will be answered asynchronously by the support team."
        ),
    }


def support_status(user, ticket_id: int) -> dict:
    if user is None:
        return {"ok": False, "code": "UNAUTHENTICATED", "message": "Sign in to check support."}
    case = db.session.scalar(
        select(SupportConversation).where(
            SupportConversation.id == int(ticket_id),
            SupportConversation.user_id == user.id,
        )
    )
    if case is None:
        return {"ok": False, "code": "NOT_FOUND", "message": "Support ticket not found."}
    if case.status == "closed":
        status = SUPPORT_CLOSED
    elif case.status == "pending":
        status = AGENT_ASSIGNED
    else:
        status = WAITING_FOR_AGENT
    return {
        "ok": True,
        "ticket_id": case.id,
        "ticket_number": f"NH-SUP-{case.id:04d}",
        "status": status,
        "queue_status": WAITING_FOR_AGENT if status == WAITING_FOR_AGENT else status,
        "agent_available": False,
        "live_chat": False,
    }


# ── Secure navigation registry ──────────────────────────────────────────────
NAVIGATION_ROUTES = {
    "home": {"endpoint": "main.index", "requires_auth": False, "roles": None, "label": "Home"},
    "menu": {"endpoint": "main.menu", "requires_auth": False, "roles": None, "label": "Browse menu"},
    "search": {"endpoint": "main.search", "requires_auth": False, "roles": None, "label": "Search"},
    "deals": {"endpoint": "main.deals", "requires_auth": False, "roles": None, "label": "Deals"},
    "cart": {"endpoint": "orders.cart", "requires_auth": True, "roles": None, "label": "Cart"},
    "checkout": {"endpoint": "orders.checkout", "requires_auth": True, "roles": None, "label": "Checkout"},
    "orders": {"endpoint": "orders.my_orders", "requires_auth": True, "roles": None, "label": "Order history"},
    "profile": {"endpoint": "auth.account", "requires_auth": True, "roles": None, "label": "Profile"},
    "seller_dashboard": {"endpoint": "seller.dashboard", "requires_auth": True,
                          "roles": {"seller"}, "label": "Seller dashboard"},
    "support": {"endpoint": "support.customer_cases", "requires_auth": True, "roles": None,
                "label": "Support"},
    "wishlist": {"endpoint": "wishlist.index", "requires_auth": True, "roles": None, "label": "Wishlist"},
    "ai_assistant": {"endpoint": "ai.index", "requires_auth": False, "roles": None,
                     "label": "AI assistant"},
    "login": {"endpoint": "auth.login", "requires_auth": False, "roles": None, "label": "Sign in"},
}

_NAV_KEYWORDS = [
    ("checkout", ("checkout", "চেকআউট", "payment page")),
    ("cart", ("cart", "কার্ট", "basket", "ঝুড়ি", "ঝুড়ি")),
    ("orders", ("order history", "my orders", "orders", "অর্ডার হিস্ট্রি", "আমার অর্ডার")),
    ("profile", ("profile", "account", "প্রোফাইল", "অ্যাকাউন্ট")),
    ("seller_dashboard", ("seller dashboard", "সেলার ড্যাশবোর্ড")),
    ("search", ("search", "খুঁজো", "খুঁজুন", "সার্চ")),
    ("support", ("support", "সাপোর্ট", "সহায়তা")),
    ("wishlist", ("wishlist", "উইশলিস্ট")),
    ("deals", ("deals", "অফার")),
    ("menu", ("menu", "মেনু", "products page", "সব প্রোডাক্ট")),
    ("home", ("home", "হোম", "homepage")),
]


def detect_navigation_intent(text: str) -> str | None:
    lowered = str(text or "").lower()
    if not any(word in lowered for word in ("go", "open", "show", "যাও", "খোলো", "দেখাও", "নিয়ে যাও", "নিয়ে যাও", "page")):
        return None
    for key, keywords in _NAV_KEYWORDS:
        if any(keyword in lowered for keyword in keywords):
            return key
    return None


def resolve_navigation(destination: str, user=None) -> dict:
    key = str(destination or "").strip().lower()
    route = NAVIGATION_ROUTES.get(key)
    if route is None:
        return {"ok": False, "code": "UNKNOWN_ROUTE", "message": "That page is not available."}
    if route["requires_auth"] and user is None:
        return {
            "ok": False,
            "code": "AUTH_REQUIRED",
            "message": "Sign in to open that page.",
            "login_url": url_for("auth.login"),
        }
    if route["roles"] and getattr(user, "role", None) not in route["roles"]:
        return {"ok": False, "code": "FORBIDDEN", "message": "You do not have access to that page."}
    return {
        "ok": True,
        "route": key,
        "label": route["label"],
        "url": url_for(route["endpoint"]),
    }


def navigate_from_text(text: str, user=None) -> dict:
    key = detect_navigation_intent(text)
    if key is None:
        return {"ok": False, "code": "UNKNOWN_ROUTE", "message": "I did not recognise that page."}
    return resolve_navigation(key, user)
