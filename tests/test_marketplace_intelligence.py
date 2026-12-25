"""Tests for read-only marketplace intelligence endpoints and engines."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.ai.offline import LANGUAGE_REGISTRY
from app.extensions import db
from app.models import (
    Category,
    Order,
    Product,
    Review,
    SellerProfile,
    User,
    WishlistItem,
)


def _make_user(email, role="customer", password="password123"):
    user = User(email=email, role=role)
    user.set_password(password)
    db.session.add(user)
    db.session.commit()
    return user.id


def _sign_in(client, user_id, auth_version=0):
    with client.session_transaction() as session:
        session["user_id"] = user_id
        session["auth_version"] = auth_version


def _sign_out(client):
    with client.session_transaction() as session:
        session.clear()


def _category(name="Grocery", slug="grocery-int"):
    category = Category(name=name, slug=slug, is_active=True)
    db.session.add(category)
    db.session.commit()
    return category


def _product(name, slug, price, stock=10, category=None, seller_id=None):
    product = Product(
        category=category or _category(name=f"Cat {name}"[:60], slug=f"cat-{slug}"[:80]),
        seller_id=seller_id,
        name=name,
        slug=slug,
        description=f"{name} description",
        price=Decimal(price),
        stock_quantity=stock,
        is_available=True,
        moderation_status="approved",
    )
    db.session.add(product)
    db.session.commit()
    return product.id


def _order(order_number, user_id, total, *, status="pending", delivery_status="unassigned",
           rider_id=None, payment_method="cod", created_at=None, delivered_at=None,
           delivery_note=None):
    order = Order(
        order_number=order_number,
        user_id=user_id,
        rider_id=rider_id,
        seller_id=None,
        customer_name="Test Buyer",
        phone="01712345678",
        email="buyer@example.com",
        address="House 1, Road 2, Mirpur, Dhaka",
        city="Dhaka",
        total=Decimal(total),
        delivery_fee=Decimal("2.50"),
        discount_amount=Decimal("0.00"),
        payment_method=payment_method,
        status=status,
        delivery_status=delivery_status,
        delivered_at=delivered_at,
        delivery_note=delivery_note,
        created_at=created_at or datetime.now(UTC),
    )
    db.session.add(order)
    db.session.commit()
    return order.id


def test_voice_language_matrix_is_honest(client, app):
    response = client.get("/api/v1/intelligence/voice/languages")
    assert response.status_code == 200
    data = response.get_json()["data"]
    assert data["text_understanding_languages"] == len(LANGUAGE_REGISTRY) >= 50
    assert data["speech_recognition_browser_hint_languages"] <= data["text_understanding_languages"]
    assert data["offline_speech_packs_installed"] == 0
    assert data["voice_command_languages"] == ["en", "bn", "banglish", "hi"]
    assert "not verified offline speech" in data["note"]


def test_budget_cheapest_and_alternatives_use_real_catalog(client, app):
    with app.app_context():
        category = _category()
        _product("Cheap Rice", "cheap-rice", "50.00", stock=5, category=category)
        _product("Mid Rice", "mid-rice", "80.00", stock=5, category=category)
        _product("Expensive Rice", "expensive-rice", "500.00", stock=5, category=category)
        _product("Missing Rice", "missing-rice", "40.00", stock=0, category=category)
        source_id = _product("Source Rice", "source-rice", "100.00", stock=5, category=category)
    budget = client.get("/api/v1/intelligence/budget?max_price=100&q=Rice")
    assert budget.status_code == 200, budget.get_json()
    items = budget.get_json()["data"]["items"]
    prices = [Decimal(item["price"]) for item in items]
    assert prices == sorted(prices)
    assert all(price <= Decimal("100.00") for price in prices)
    assert all(item["available_stock"] > 0 for item in items)
    assert "missing-rice" not in {item["slug"] for item in items}

    cheapest = client.get("/api/v1/intelligence/products/cheapest?q=Rice")
    assert cheapest.status_code == 200
    cheapest_items = cheapest.get_json()["data"]["items"]
    assert cheapest_items[0]["slug"] != "missing-rice"
    assert Decimal(cheapest_items[0]["price"]) <= Decimal(cheapest_items[-1]["price"])

    alternatives = client.get(f"/api/v1/intelligence/products/alternatives/{source_id}")
    assert alternatives.status_code == 200
    rows = alternatives.get_json()["data"]["alternatives"]
    assert {row["slug"] for row in rows}.isdisjoint({"source-rice", "missing-rice"})
    assert rows[0]["slug"] == "mid-rice"
    assert rows[0]["reason"] == "cheaper_in_same_category"

    invalid_budget = client.get("/api/v1/intelligence/budget?max_price=abc")
    assert invalid_budget.status_code == 422
    missing_alt = client.get("/api/v1/intelligence/products/alternatives/99999")
    assert missing_alt.status_code == 404


def test_compare_products_uses_approved_ratings(client, app):
    with app.app_context():
        first = _product("First Item", "first-item", "120.00", stock=4)
        second = _product("Second Item", "second-item", "90.00", stock=0)
        user_id = _make_user("rater@example.com")
        db.session.add_all([
            Review(product_id=first, user_id=user_id, rating=5, author_name="A", status="approved"),
            Review(product_id=first, user_id=user_id, rating=3, author_name="A", status="pending"),
            Review(product_id=second, user_id=user_id, rating=2, author_name="B", status="approved"),
        ])
        db.session.commit()
    response = client.post(
        "/api/v1/intelligence/products/compare",
        json={"slugs": ["first-item", "second-item"]},
    )
    assert response.status_code == 200, response.get_json()
    data = response.get_json()["data"]
    by_slug = {row["slug"]: row for row in data["products"]}
    assert by_slug["first-item"]["average_rating"] == 5.0
    assert data["cheapest_available_slug"] == "first-item"
    assert data["best_rated_slug"] == "first-item"
    bad = client.post("/api/v1/intelligence/products/compare", json={"slugs": ["only-one"]})
    assert bad.status_code == 422


def test_review_sentiment_uses_only_approved_reviews(client, app):
    with app.app_context():
        product_id = _product("Reviewed Item", "reviewed-item", "60.00", stock=3)
        user_id = _make_user("reviewer@example.com")
        db.session.add_all([
            Review(product_id=product_id, user_id=user_id, rating=5, author_name="R", status="approved"),
            Review(product_id=product_id, user_id=user_id, rating=4, author_name="R", status="approved"),
            Review(product_id=product_id, user_id=user_id, rating=1, author_name="R", status="pending"),
        ])
        db.session.commit()
    response = client.get("/api/v1/intelligence/reviews/sentiment/reviewed-item")
    assert response.status_code == 200
    data = response.get_json()["data"]
    assert data["approved_review_count"] == 2
    assert data["sentiment"] == {"positive": 2, "neutral": 0, "negative": 0}
    assert data["average_rating"] == 4.5
    assert client.get("/api/v1/intelligence/reviews/sentiment/missing-item").status_code == 404


def test_delivery_estimate_owner_scope_and_honest_labels(client, app):
    with app.app_context():
        owner_id = _make_user("owner-est@example.com")
        other_id = _make_user("other-est@example.com")
        delivered_at = datetime.now(UTC)
        pending_id = _order(
            "EST-PENDING", owner_id, "100.00", status="confirmed",
            delivery_status="assigned", created_at=datetime.now(UTC),
        )
        delivered_id = _order(
            "EST-DONE", owner_id, "100.00", status="delivered", delivery_status="delivered",
            delivered_at=delivered_at,
        )
        pending_number = db.session.get(Order, pending_id).order_number
        delivered_number = db.session.get(Order, delivered_id).order_number

    assert client.get(f"/api/v1/intelligence/delivery/estimate/{pending_number}").status_code == 401
    _sign_in(client, owner_id)
    estimate = client.get(f"/api/v1/intelligence/delivery/estimate/{pending_number}")
    assert estimate.status_code == 200
    data = estimate.get_json()["data"]
    assert data["is_estimate"] is True
    assert data["basis"] == "delivery_status_window"
    assert "No GPS location" in data["note"]
    done = client.get(f"/api/v1/intelligence/delivery/estimate/{delivered_number}").get_json()["data"]
    assert done["is_estimate"] is False
    assert done["delivered"] is True

    _sign_out(client)
    _sign_in(client, other_id)
    assert client.get(f"/api/v1/intelligence/delivery/estimate/{pending_number}").status_code == 404


def test_delivery_exceptions_are_role_scoped(client, app):
    with app.app_context():
        rider_id = _make_user("rider-est@example.com", role="rider")
        customer_id = _make_user("cust-est@example.com")
        admin_id = _make_user("admin-est@example.com", role="admin")
        _order("FAIL-1", customer_id, "90.00", delivery_status="failed",
               rider_id=rider_id, delivery_note="Customer unreachable")
    _sign_in(client, customer_id)
    assert client.get("/api/v1/intelligence/delivery/exceptions").status_code == 403

    _sign_out(client)
    _sign_in(client, rider_id)
    rider = client.get("/api/v1/intelligence/delivery/exceptions")
    assert rider.status_code == 200
    assert rider.get_json()["data"]["count"] == 1
    assert rider.get_json()["data"]["orders"][0]["order_number"] == "FAIL-1"

    _sign_out(client)
    _sign_in(client, admin_id)
    staff = client.get("/api/v1/intelligence/delivery/exceptions")
    assert staff.status_code == 200


def test_suspicious_orders_are_staff_only_and_explainable(client, app):
    now = datetime.now(UTC)
    with app.app_context():
        customer_id = _make_user("risk-customer@example.com")
        admin_id = _make_user("risk-admin@example.com", role="admin")
        for index in range(3):
            _order(
                f"RISK-{index}", customer_id, "25000.00",
                created_at=now - timedelta(hours=index),
            )
    _sign_in(client, customer_id)
    assert client.get("/api/v1/intelligence/suspicious-orders").status_code == 403

    _sign_out(client)
    _sign_in(client, admin_id)
    response = client.get("/api/v1/intelligence/suspicious-orders")
    assert response.status_code == 200
    data = response.get_json()["data"]
    assert data["flagged_count"] == 3
    first = data["orders"][0]
    assert "high_value_order" in first["reasons"]
    assert "high_order_velocity_24h" in first["reasons"]
    assert "not proof of fraud" in data["note"]


def test_seller_low_stock_and_watchlist(client, app):
    with app.app_context():
        seller_id = _make_user("seller-int@example.com", role="seller")
        seller = db.session.get(User, seller_id)
        seller.seller_profile = SellerProfile(
            store_name="Test Store", contact_name="Seller", phone="01712345678",
            approval_status="approved",
        )
        db.session.commit()
        _product("Low Stock Item", "low-stock-item", "45.00", stock=3, seller_id=seller_id)
        _product("Healthy Stock Item", "healthy-stock-item", "45.00", stock=50, seller_id=seller_id)

        customer_id = _make_user("watch-int@example.com")
        product_id = _product("Watched Item", "watched-item", "75.00", stock=6)
        db.session.add(WishlistItem(user_id=customer_id, product_id=product_id))
        db.session.commit()

    _sign_in(client, seller_id)
    low = client.get("/api/v1/intelligence/seller/low-stock?threshold=5")
    assert low.status_code == 200, low.get_json()
    data = low.get_json()["data"]
    assert [item["slug"] for item in data["items"]] == ["low-stock-item"]
    assert data["count"] == 1

    _sign_out(client)
    _sign_in(client, customer_id)
    assert client.get("/api/v1/intelligence/seller/low-stock").status_code == 403
    watch = client.get("/api/v1/intelligence/watchlist")
    assert watch.status_code == 200
    body = watch.get_json()["data"]
    assert body["alerts_enabled"] is False
    assert body["items"][0]["slug"] == "watched-item"
    assert body["items"][0]["in_stock"] is True
