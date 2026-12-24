"""Seller-facing AI workflow. All generated copy is returned as a draft suggestion."""

import json
import re

from flask import current_app

from .core.permissions import AI_SCOPE_SELLER
from .core.provider import AIService
from .seller_tools import (
    build_seller_tool_registry,
    get_seller_price_context_tool,
)


def _bounded(value, maximum):
    return str(value or "").strip()[:maximum]


def _json_suggestion(answer, *, valid_categories=()):
    text = str(answer or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.I)
    try:
        value = json.loads(text)
    except (TypeError, ValueError):
        return {"description": text[:3000], "bullets": [], "keywords": [], "tags": []}
    if not isinstance(value, dict):
        return {"description": text[:3000], "bullets": [], "keywords": [], "tags": []}
    def string_list(key, maximum, item_limit):
        items = value.get(key, [])
        if not isinstance(items, list):
            return []
        return [_bounded(item, maximum) for item in items[:item_limit] if isinstance(item, str)]

    translations = value.get("translations")
    if not isinstance(translations, dict):
        translations = {}
    category = _bounded(value.get("category"), 100)
    allowed_categories = {str(item) for item in valid_categories}
    return {
        "title": _bounded(value.get("title"), 160),
        "description": _bounded(value.get("description"), 3000),
        "bullets": string_list("bullets", 220, 8),
        "category": category if category in allowed_categories else None,
        "tags": string_list("tags", 40, 12),
        "keywords": string_list("keywords", 60, 12),
        "seo_title": _bounded(value.get("seo_title"), 160),
        "seo_description": _bounded(value.get("seo_description"), 300),
        "translations": {
            locale: {"title": _bounded(item.get("title"), 160),
                     "description": _bounded(item.get("description"), 3000)}
            for locale, item in translations.items()
            if locale in {"en_US", "bn_BD", "hi_IN"} and isinstance(item, dict)
        },
        "unknown_attributes": string_list("unknown_attributes", 160, 10),
    }


def generate_listing_suggestion(user, *, title="", description="", product_id=None,
                                competitor_price=None):
    """Return a validated listing draft and actual owner-scoped quality context."""
    registry = build_seller_tool_registry()
    args = {"title": _bounded(title, 160), "description": _bounded(description, 3000)}
    if product_id:
        args["product_id"] = int(product_id)
    listing = registry.call("get_seller_listing_context", scope=AI_SCOPE_SELLER,
                            user=user, arguments=args)
    if not listing.get("ok"):
        return {"ok": False, "answer": "The listing could not be loaded for this seller account."}
    quality = registry.call("get_seller_listing_quality", scope=AI_SCOPE_SELLER,
                            user=user, arguments=args).get("result", {})
    duplicate_args = {"title": args["title"], "description": args["description"], "limit": 5}
    if product_id:
        duplicate_args["product_id"] = int(product_id)
    duplicates = registry.call("find_seller_duplicates", scope=AI_SCOPE_SELLER,
                               user=user, arguments=duplicate_args).get("result", [])
    facts = {"seller_listing": listing.get("result"), "quality_review": quality,
             "similar_public_listings": duplicates,
             "proposal_only": True}
    prompt = (
        "Create an optional marketplace listing draft from the seller-provided fields. "
        "Return one JSON object with title, description, bullets, category, tags, keywords, "
        "seo_title, seo_description, translations (en_US, bn_BD, hi_IN), and unknown_attributes. "
        "Do not invent specifications, certifications, materials, sizes, or compatibility. "
        "If an attribute is unknown, put its name in unknown_attributes. Suggest a category only "
        "from the supplied active category list. Similar listings are review hints, not proof of copying. "
        "The seller must review and save any changes themselves."
    )
    service = AIService(current_app.config)
    result = service.respond(prompt, scope=AI_SCOPE_SELLER, user=user,
                             context={"draft_title": args["title"],
                                      "draft_description": args["description"],
                                      "seller_facts": facts}, tools=registry)
    if result.get("ok"):
        suggestion = _json_suggestion(
            result.get("answer"),
            valid_categories=(listing.get("result") or {}).get("valid_categories", ()),
        )
        return {"ok": True, "answer": "Draft suggestions are ready for your review.",
                "suggestion": suggestion, "quality": quality,
                "similar_listings": duplicates[:5], "model_generated": True}
    suggestion = {
        "title": args["title"], "description": args["description"],
        "bullets": [], "category": (listing.get("result") or {}).get("existing_product", {}).get("category"),
        "tags": [], "keywords": re.findall(r"[\w-]+", args["title"].lower())[:8],
        "seo_title": args["title"][:160], "seo_description": "",
        "translations": {}, "unknown_attributes": [],
    }
    return {"ok": False, "answer": "AI writing is unavailable. The current listing was not changed; review these data-based quality hints.",
            "suggestion": suggestion, "quality": quality,
            "similar_listings": duplicates[:5], "model_generated": False}


def run_seller_query(user, prompt):
    """Answer seller analytics questions database-first; escalate only for complex reasoning."""
    from .core.hybrid import (
        CAT_COMPLEX_REASONING,
        classify_hybrid_route,
        evaluate_answer_confidence,
        minimize_provider_context,
        should_escalate_to_online,
    )
    from .core.intents import detect_intent
    from .knowledge import get_stock_intelligence

    registry = build_seller_tool_registry()
    text = str(prompt or "").strip()[:2000]
    lowered = text.lower()
    detected = detect_intent(text, scope=AI_SCOPE_SELLER)
    route = classify_hybrid_route(text, scope=AI_SCOPE_SELLER, detected=detected)

    # Execute authoritative seller-scoped database tool FIRST (zero AI API credits).
    if any(term in lowered for term in ("low stock", "out of stock", "stock kom", "স্টক কম", "স্টক শেষ", "available stock")):
        stock_data = get_stock_intelligence(user=user, query="")
        if not stock_data.get("ok"):
            return {
                "ok": False,
                "scope": AI_SCOPE_SELLER,
                "answer": stock_data.get("error", "Access denied."),
                "data": stock_data,
                "tools_used": ["get_stock_intelligence"],
                "provider": "database_local",
                "answer_source": "database",
                "permission_denied": bool(stock_data.get("permission_denied")),
                "route_category": route.category,
                "escalated_to_online": False,
                "data_freshness": "live_database",
                "as_of": stock_data.get("as_of"),
            }
        low_count = stock_data["low_stock_count"]
        oos_count = stock_data["out_of_stock_count"]
        answer = (
            f"Your store inventory summary: {stock_data['in_stock_count']} in stock, "
            f"{low_count} low stock (≤ {stock_data['low_stock_threshold']}), and {oos_count} out of stock."
        )
        return {
            "ok": True,
            "scope": AI_SCOPE_SELLER,
            "answer": answer,
            "data": stock_data,
            "stock_summary": stock_data,
            "tools_used": ["get_stock_intelligence"],
            "provider": "database_local",
            "answer_source": "database",
            "route_category": route.category,
            "escalated_to_online": False,
            "data_freshness": "live_database",
            "as_of": stock_data.get("as_of"),
        }

    if any(term in lowered for term in ("forecast", "stockout", "stock-out", "demand", "inventory", "স্টক", "মজুদ")):
        tool = "get_seller_inventory_forecast"
    else:
        tool = "get_seller_insights"

    data = registry.call(tool, scope=AI_SCOPE_SELLER, user=user)
    local_ok = bool(data.get("ok"))
    local_result = data.get("result") if local_ok else {}
    confidence = evaluate_answer_confidence(
        intent_reliability=detected.confidence,
        entity_resolved=local_ok,
        result_complete=bool(local_result),
        data_freshness=1.0,
        permission_verified=local_ok,
        tool_succeeded=local_ok,
    )

    provider_configured = bool(
        current_app.config.get("AI_ENABLED")
        and str(current_app.config.get("AI_PROVIDER") or "").strip().lower() not in {"", "disabled", "none"}
        and current_app.config.get("AI_API_KEY")
        and current_app.config.get("AI_MODEL")
        and current_app.config.get("AI_BASE_URL")
    )
    escalate, _reason = should_escalate_to_online(
        route, confidence, provider_configured=provider_configured, permission_denied=not local_ok,
    )
    if escalate and route.category == CAT_COMPLEX_REASONING:
        service = AIService(current_app.config)
        result = service.respond(
            text, scope=AI_SCOPE_SELLER, user=user,
            context={"request_kind": "seller analytics", "seller_snapshot": minimize_provider_context(local_result)},
            tools=registry,
        )
        if result.get("ok"):
            return {
                **result,
                "data": local_result,
                "tools_used": list(dict.fromkeys([tool, *(result.get("tools_used") or [])])),
                "answer_source": "online_ai",
                "route_category": route.category,
                "escalated_to_online": True,
                "confidence": confidence.score,
                "confidence_tier": confidence.tier,
                "data_freshness": "live_database",
            }

    answer = (
        "Seller inventory and sales pace from your own account:"
        if tool == "get_seller_inventory_forecast"
        else "Sales and inventory insight from your own seller account:"
    )
    return {
        "ok": local_ok,
        "scope": AI_SCOPE_SELLER,
        "answer": answer if local_ok else data.get("error", "Seller data is unavailable."),
        "data": local_result,
        "tools_used": [tool],
        "provider": "database_local",
        "answer_source": "database",
        "route_category": route.category,
        "escalated_to_online": False,
        "confidence": confidence.score,
        "confidence_tier": confidence.tier,
        "permission_denied": not local_ok,
        "data_freshness": "live_database",
    }


def get_seller_price_suggestion(user, *, product_id, competitor_price=None):
    """Provide an informational reference from public category data and seller input."""
    from decimal import Decimal
    context = get_seller_price_context_tool(user=user, product_id=product_id,
                                            competitor_price=competitor_price)
    median = Decimal(context["marketplace_category_median_bdt"]) if context.get("marketplace_category_median_bdt") else None
    current = Decimal(context["current_price_bdt"])
    competitor = Decimal(context["seller_supplied_competitor_price_bdt"]) if context.get("seller_supplied_competitor_price_bdt") else None
    if median is None:
        reference = None
        answer = "There are not enough public category prices for a comparison."
    else:
        reference = median.quantize(Decimal("0.01"))
        answer = "Compare your current price with this public category sample; this is only a reference, not a market-wide competitor survey."
    data = {**context, "suggested_reference_bdt": str(reference) if reference is not None else None,
            "current_vs_reference": ("above" if current > reference else "below" if current < reference else "at") if reference is not None else None,
            "competitor_comparison": ("above" if competitor > reference else "below" if competitor < reference else "at") if competitor is not None and reference is not None else None,
            "note": "No listing price was changed. The seller decides whether to update it."}
    return {"ok": True, "scope": AI_SCOPE_SELLER, "answer": answer, "data": data,
            "tools_used": ["get_seller_price_context"]}
