"""Flask/SQLAlchemy integration tests for Database-First Hybrid AI.

NOTE: Requires Flask, SQLAlchemy, and pytest in the Python environment.
In containers without those packages installed, run `python3 -m py_compile
tests/test_hybrid_ai_integration.py` for syntax verification and execute
`python -m pytest tests/test_hybrid_ai_integration.py -q` once dependencies
are installed in CI or locally.
"""

from __future__ import annotations

from decimal import Decimal
from unittest.mock import patch

from app import create_app
from app.ai.core.credit_guard import ai_usage_metrics, hybrid_cache, request_deduplicator, token_budget_guard
from app.ai.knowledge import (
    get_order_intelligence,
    get_stock_intelligence,
    resolve_shop_knowledge,
    search_products_knowledge,
)
from app.ai.marketplace_tools import handle_marketplace_ai_query
from app.config import TestingConfig
from app.extensions import db
from app.models import Category, Order, Product, SellerProfile, User


class _HybridTestConfig(TestingConfig):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    WTF_CSRF_ENABLED = False
    AI_ENABLED = True
    AI_PROVIDER = "openai_compatible"
    AI_API_KEY = "test-key-never-real"
    AI_MODEL = "gpt-test"
    AI_BASE_URL = "https://example.invalid/v1"


def _setup_app():
    app = create_app(_HybridTestConfig)
    hybrid_cache.invalidate_all()
    request_deduplicator.clear()
    token_budget_guard.reset()
    ai_usage_metrics.reset()
    return app


def _seed_marketplace():
    cat = Category(name="Audio", slug="audio", is_active=True)
    seller_a = User(email="sellera@example.com", password_hash="x", role="seller", is_active=True)
    seller_b = User(email="sellerb@example.com", password_hash="x", role="seller", is_active=True)
    cust_a = User(email="custa@example.com", password_hash="x", role="customer", is_active=True)
    cust_b = User(email="custb@example.com", password_hash="x", role="customer", is_active=True)
    admin = User(email="admin@example.com", password_hash="x", role="admin", is_active=True)
    db.session.add_all([cat, seller_a, seller_b, cust_a, cust_b, admin])
    db.session.flush()

    db.session.add_all([
        SellerProfile(
            user_id=seller_a.id, store_name="Dhaka Sound Hub", contact_name="Seller A",
            phone="01712345678", approval_status="approved",
        ),
        SellerProfile(
            user_id=seller_b.id, store_name="Sylhet Gadgets", contact_name="Seller B",
            phone="01812345678", approval_status="approved",
        ),
    ])
    prod_a = Product(
        name="Apex Wireless Headphones",
        slug="apex-wireless-headphones",
        description="Wireless over-ear headphones with active noise cancellation.",
        price=Decimal("1800.00"),
        stock_quantity=3,  # low stock
        is_available=True,
        moderation_status="approved",
        category_id=cat.id,
        seller_id=seller_a.id,
    )
    prod_b = Product(
        name="Sylhet Bass Earbuds",
        slug="sylhet-bass-earbuds",
        description="Wireless bass earbuds with charging case.",
        price=Decimal("1200.00"),
        stock_quantity=0,  # out of stock
        is_available=True,
        moderation_status="approved",
        category_id=cat.id,
        seller_id=seller_b.id,
    )
    db.session.add_all([prod_a, prod_b])
    db.session.flush()

    order_a = Order(
        order_number="NH-1001",
        user_id=cust_a.id,
        seller_id=seller_a.id,
        customer_name="Customer A",
        phone="01712345678",
        email="custa@example.com",
        address="House 1, Road 2, Mirpur, Dhaka",
        city="Dhaka",
        status="confirmed",
        delivery_status="assigned",
        total=Decimal("1860.00"),
        delivery_fee=Decimal("60.00"),
        payment_method="cod",
    )
    order_b = Order(
        order_number="NH-2002",
        user_id=cust_b.id,
        seller_id=seller_b.id,
        customer_name="Customer B",
        phone="01812345678",
        email="custb@example.com",
        address="House 3, Road 4, Sylhet",
        city="Sylhet",
        status="delivered",
        delivery_status="delivered",
        total=Decimal("1260.00"),
        delivery_fee=Decimal("60.00"),
        payment_method="cod",
    )
    db.session.add_all([order_a, order_b])
    db.session.commit()
    return {
        "seller_a": seller_a,
        "seller_b": seller_b,
        "cust_a": cust_a,
        "cust_b": cust_b,
        "admin": admin,
    }


def test_database_first_queries_never_call_online_provider():
    app = _setup_app()
    with app.app_context():
        db.create_all()
        users = _seed_marketplace()

        with patch("app.ai.marketplace_tools.AIService.respond") as mocked_ai:
            res_prod = handle_marketplace_ai_query("Find headphones under 2000 BDT", user=users["cust_a"])
            assert res_prod["ok"] is True
            assert res_prod["escalated_to_online"] is False
            assert res_prod["answer_source"] == "database"
            assert any(p["slug"] == "apex-wireless-headphones" for p in res_prod["products"])

            res_shop = handle_marketplace_ai_query("Show Dhaka Sound Hub shop", user=None)
            assert res_shop["ok"] is True
            assert res_shop["escalated_to_online"] is False
            assert any(s["store_name"] == "Dhaka Sound Hub" for s in res_shop["shops"])

            res_order = handle_marketplace_ai_query("Where is my order NH-1001?", user=users["cust_a"])
            assert res_order["ok"] is True
            assert res_order["escalated_to_online"] is False
            assert res_order["orders"][0]["order_number"] == "NH-1001"

            res_faq = handle_marketplace_ai_query("Do you accept bKash or Cash on Delivery?", user=None)
            assert res_faq["ok"] is True
            assert res_faq["answer_source"] == "local_faq"
            assert mocked_ai.call_count == 0


def test_role_and_ownership_isolation_enforced():
    app = _setup_app()
    with app.app_context():
        db.create_all()
        users = _seed_marketplace()

        # Guest/customer cannot read private low-stock inventory report
        assert get_stock_intelligence(user=None)["permission_denied"] is True
        assert get_stock_intelligence(user=users["cust_a"])["permission_denied"] is True

        # Seller A sees ONLY Seller A's products
        seller_a_stock = get_stock_intelligence(user=users["seller_a"])
        assert seller_a_stock["ok"] is True
        assert seller_a_stock["total_products"] == 1
        assert seller_a_stock["low_stock_items"][0]["slug"] == "apex-wireless-headphones"

        # Customer A cannot read Customer B's order NH-2002
        cross_order = get_order_intelligence(user=users["cust_a"], order_number="NH-2002")
        assert cross_order["ok"] is True
        assert cross_order["orders"] == []

        # SQL injection payloads are safely parameterized
        inj = search_products_knowledge(query="' OR 1=1 --")
        assert inj["count"] == 0

        # Public shop resolver returns approved stores only
        shops = resolve_shop_knowledge(query="Dhaka")
        assert shops["count"] == 1
        assert shops["shops"][0]["store_name"] == "Dhaka Sound Hub"


def test_admin_only_ai_metrics_endpoint_rbac():
    app = _setup_app()
    with app.app_context():
        db.create_all()
        users = _seed_marketplace()
        client = app.test_client()

        # Unauthenticated -> 401
        assert client.get("/api/v1/ai/metrics").status_code == 401

        # Non-admin customer -> 403
        with client.session_transaction() as sess:
            sess["user_id"] = users["cust_a"].id
            sess["auth_version"] = users["cust_a"].auth_version
        assert client.get("/api/v1/ai/metrics").status_code == 403

        # Admin -> 200 with measured metrics and no fabricated savings
        with client.session_transaction() as sess:
            sess["user_id"] = users["admin"].id
            sess["auth_version"] = users["admin"].auth_version
        resp = client.get("/api/v1/ai/metrics")
        assert resp.status_code == 200
        data = resp.get_json()["data"]
        assert data["token_source"] == "provider_reported_only"
        assert data["estimated_credit_savings"] is None
