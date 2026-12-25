"""Tests for the autonomous shopping, order, delivery, navigation and support engines."""

from decimal import Decimal

from app.extensions import db
from app.models import (
    Category,
    Order,
    Product,
    ProductVariant,
    SupportConversation,
    User,
)
from app.services.autonomous_shopping import (
    NAVIGATION_ROUTES,
    STATUS_AVAILABLE,
    STATUS_OUT_OF_STOCK,
    STATUS_PARTIALLY_AVAILABLE,
    STATUS_PRODUCT_NOT_FOUND,
    STATUS_REQUIRES_CLARIFICATION,
    build_order_preview,
    cancel_customer_order,
    parse_shopping_list,
    resolve_navigation,
    track_delivery,
    verify_shopping_items,
)


def _make_user(email, role="customer", password="password123"):
    user = User(email=email, role=role)
    user.set_password(password)
    db.session.add(user)
    db.session.commit()
    return user


def _make_category():
    category = Category(name="Grocery", slug="grocery-test", is_active=True)
    db.session.add(category)
    db.session.commit()
    return category


def _make_product(name, slug, price="100.00", stock=10, category=None, variants=None):
    product = Product(
        category=category or _make_category(),
        name=name,
        slug=slug,
        description=f"{name} test item",
        price=Decimal(price),
        stock_quantity=stock,
        is_available=True,
        moderation_status="approved",
    )
    db.session.add(product)
    db.session.flush()
    for option_value, variant_stock, variant_price in variants or []:
        product.variants.append(
            ProductVariant(
                option_name="Size",
                option_value=option_value,
                sku=f"{slug}-{option_value}",
                price=Decimal(variant_price) if variant_price else None,
                stock_quantity=variant_stock,
                is_active=True,
            )
        )
    db.session.commit()
    return product


def _login(client, email, password="password123"):
    response = client.post(
        "/api/v1/auth/login", json={"email": email, "password": password}
    )
    assert response.status_code == 200, response.get_json()


def test_parse_bangla_banglish_and_english_lists():
    bangla = parse_shopping_list("৫ কেজি চাল, ২ লিটার তেল এবং ১ কেজি ডাল")
    assert [(item["query"], item["quantity"], item["unit"]) for item in bangla] == [
        ("চাল", 5, "kg"),
        ("তেল", 2, "liter"),
        ("ডাল", 1, "kg"),
    ]
    banglish = parse_shopping_list("10 kg chal, 5 liter tel ar 2 packet doodh")
    assert [(item["query"], item["quantity"], item["unit"]) for item in banglish] == [
        ("chal", 10, "kg"),
        ("tel", 5, "liter"),
        ("doodh", 2, "packet"),
    ]
    assert parse_shopping_list("") == []
    assert parse_shopping_list("লাগবে আর চাই") == []


def test_verify_shopping_items_reports_real_stock_status(app):
    category = _make_category()
    _make_product("Miniket Rice", "miniket-rice", price="70.00", stock=8, category=category)
    _make_product("Soybean Oil", "soybean-oil", price="180.00", stock=0, category=category)
    _make_product("Red Lentil", "red-lentil", price="140.00", stock=2, category=category)

    verified = verify_shopping_items(
        [
            {"query": "Miniket Rice", "quantity": 5, "unit": "kg", "raw": "x"},
            {"query": "Soybean Oil", "quantity": 2, "unit": "liter", "raw": "x"},
            {"query": "Red Lentil", "quantity": 5, "unit": "kg", "raw": "x"},
            {"query": "Unobtainium Spice", "quantity": 1, "unit": "unit", "raw": "x"},
        ]
    )
    by_query = {item["query"]: item for item in verified}
    assert by_query["Miniket Rice"]["status"] == STATUS_AVAILABLE
    assert by_query["Soybean Oil"]["status"] == STATUS_OUT_OF_STOCK
    assert by_query["Red Lentil"]["status"] == STATUS_PARTIALLY_AVAILABLE
    assert by_query["Red Lentil"]["available_quantity"] == 2
    assert by_query["Unobtainium Spice"]["status"] == STATUS_PRODUCT_NOT_FOUND

    preview = build_order_preview(verified)
    assert [item["query"] for item in preview["items"]] == ["Miniket Rice"]
    assert preview["subtotal"] == "350.00"
    assert preview["delivery_fee"] == "2.50"
    assert preview["total"] == "352.50"
    assert len(preview["unavailable"]) == 3


def test_variant_selection_and_clarification(app):
    category = _make_category()
    _make_product(
        "Mustard Oil", "mustard-oil", price="150.00", stock=0, category=category,
        variants=[("1L", 4, "300.00"), ("2L", 0, "580.00")],
    )
    verified = verify_shopping_items(
        [{"query": "Mustard Oil 1L", "quantity": 2, "unit": "liter", "raw": "x"}]
    )[0]
    assert verified["status"] == STATUS_AVAILABLE
    assert verified["variant"]["label"] == "Size: 1L"
    assert verified["unit_price"] == "300.00"

    _make_product("Basmati Rice Premium", "basmati-rice-premium", category=category)
    _make_product("Basmati Rice Express", "basmati-rice-express", category=category)
    ambiguous = verify_shopping_items(
        [{"query": "Basmati Rice", "quantity": 1, "unit": "kg", "raw": "x"}]
    )[0]
    assert ambiguous["status"] == STATUS_REQUIRES_CLARIFICATION
    assert ambiguous["candidates"]


def test_shopping_preview_confirm_creates_order_once(client, app):
    with app.app_context():
        _make_user("buyer@example.com")
        category = _make_category()
        _make_product("Miniket Rice", "miniket-rice", price="70.00", stock=10, category=category)
    _login(client, "buyer@example.com")

    preview = client.post(
        "/api/v1/ai/shopping/preview",
        json={
            "text": "5 kg Miniket Rice",
            "customer_name": "Buyer One",
            "phone": "01712345678",
            "address": "House 1, Road 2, Mirpur, Dhaka",
            "city": "Dhaka",
        },
    )
    assert preview.status_code == 200, preview.get_json()
    data = preview.get_json()["data"]
    assert data["preview"]["total"] == "352.50"
    token = data["pending_action"]["token"]

    confirmed = client.post(f"/api/v1/ai/actions/{token}/confirm")
    assert confirmed.status_code == 200, confirmed.get_json()
    assert confirmed.get_json()["data"]["result"]["orders"][0]["status"] == "pending"

    with app.app_context():
        orders = db.session.query(Order).filter_by(user_id=1).all()
        assert len(orders) == 1
        assert orders[0].total == Decimal("352.50")

    # Single-use token: a retry must not create a second order.
    retry = client.post(f"/api/v1/ai/actions/{token}/confirm")
    assert retry.status_code == 409
    with app.app_context():
        assert db.session.query(Order).count() == 1


def test_changed_price_invalidates_preview(client, app):
    with app.app_context():
        _make_user("price@example.com")
        product = _make_product("Miniket Rice", "miniket-rice-price", price="70.00", stock=10)
        product_id = product.id
    _login(client, "price@example.com")
    preview = client.post(
        "/api/v1/ai/shopping/preview",
        json={
            "text": "1 kg Miniket Rice",
            "customer_name": "Buyer One",
            "phone": "01712345678",
            "address": "House 1, Road 2, Mirpur, Dhaka",
        },
    ).get_json()["data"]
    token = preview["pending_action"]["token"]
    with app.app_context():
        row = db.session.get(Product, product_id)
        row.price = Decimal("95.00")
        db.session.commit()
    changed = client.post(f"/api/v1/ai/actions/{token}/confirm")
    assert changed.status_code == 422
    assert changed.get_json()["error"]["code"] == "PRICE_CHANGED"
    with app.app_context():
        assert db.session.query(Order).count() == 0


def test_unrelated_yes_cannot_confirm_another_users_or_expired_token(client, app):
    with app.app_context():
        _make_user("owner@example.com")
        _make_user("other@example.com")
        _make_product("Miniket Rice", "miniket-rice-owner", price="70.00", stock=10)
    _login(client, "owner@example.com")
    data = client.post(
        "/api/v1/ai/shopping/preview",
        json={
            "text": "1 kg Miniket Rice",
            "customer_name": "Owner",
            "phone": "01712345678",
            "address": "House 1, Road 2, Mirpur, Dhaka",
        },
    ).get_json()["data"]
    token = data["pending_action"]["token"]
    client.post("/api/v1/auth/logout")
    _login(client, "other@example.com")
    assert client.post(f"/api/v1/ai/actions/{token}/confirm").status_code == 404
    assert client.post("/api/v1/ai/actions/not-a-real-token/confirm").status_code == 404


def test_order_cancel_ownership_and_confirmation(client, app):
    with app.app_context():
        _make_user("cancel@example.com")
        _make_user("intruder@example.com")
        _make_product("Miniket Rice", "miniket-rice-cancel", price="70.00", stock=10)
    _login(client, "cancel@example.com")
    data = client.post(
        "/api/v1/ai/shopping/preview",
        json={
            "text": "1 kg Miniket Rice",
            "customer_name": "Owner",
            "phone": "01712345678",
            "address": "House 1, Road 2, Mirpur, Dhaka",
        },
    ).get_json()["data"]
    token = data["pending_action"]["token"]
    order_number = client.post(f"/api/v1/ai/actions/{token}/confirm").get_json()["data"]["result"]["orders"][0]["order_number"]

    staged = client.post("/api/v1/ai/orders/cancel", json={"order_number": order_number})
    assert staged.status_code == 200, staged.get_json()
    cancel_token = staged.get_json()["data"]["pending_action"]["token"]
    cancelled = client.post(f"/api/v1/ai/actions/{cancel_token}/confirm")
    assert cancelled.status_code == 200, cancelled.get_json()
    assert cancelled.get_json()["data"]["result"]["status"] == "cancelled"

    client.post("/api/v1/auth/logout")
    _login(client, "intruder@example.com")
    assert client.post("/api/v1/ai/orders/cancel", json={"order_number": order_number}).status_code == 404
    with app.app_context():
        assert cancel_customer_order(
            db.session.query(User).filter_by(email="intruder@example.com").one(), order_number
        )["code"] == "NOT_FOUND"


def test_navigation_allowlist_and_access_control(client, app):
    with app.app_context():
        _make_user("nav@example.com")
    assert client.post("/api/v1/ai/navigation", json={"destination": "cart"}).status_code == 401
    _login(client, "nav@example.com")
    cart = client.post("/api/v1/ai/navigation", json={"destination": "cart"})
    assert cart.status_code == 200
    assert cart.get_json()["data"]["url"].endswith("/cart")
    assert client.post("/api/v1/ai/navigation", json={"destination": "home"}).status_code == 200
    assert client.post("/api/v1/ai/navigation", json={"destination": "https://evil.example"}).status_code == 404
    seller_page = client.post("/api/v1/ai/navigation", json={"destination": "seller_dashboard"})
    assert seller_page.status_code == 403
    assert set(NAVIGATION_ROUTES) >= {"home", "cart", "checkout", "orders", "profile", "support"}
    with app.app_context():
        user = db.session.query(User).filter_by(email="nav@example.com").one()
        assert resolve_navigation("unknown-page", user)["code"] == "UNKNOWN_ROUTE"


def test_delivery_tracking_is_owner_scoped(client, app):
    with app.app_context():
        _make_user("track@example.com")
        _make_user("someone@example.com")
        _make_product("Miniket Rice", "miniket-rice-track", price="70.00", stock=10)
    _login(client, "track@example.com")
    data = client.post(
        "/api/v1/ai/shopping/preview",
        json={
            "text": "1 kg Miniket Rice",
            "customer_name": "Owner",
            "phone": "01712345678",
            "address": "House 1, Road 2, Mirpur, Dhaka",
        },
    ).get_json()["data"]
    order_number = client.post(
        f"/api/v1/ai/actions/{data['pending_action']['token']}/confirm"
    ).get_json()["data"]["result"]["orders"][0]["order_number"]
    tracked = client.get(f"/api/v1/ai/delivery/{order_number}")
    assert tracked.status_code == 200
    assert tracked.get_json()["data"]["delivery_status"] == "unassigned"
    assert tracked.get_json()["data"]["rider_assigned"] is False
    client.post("/api/v1/auth/logout")
    _login(client, "someone@example.com")
    assert client.get(f"/api/v1/ai/delivery/{order_number}").status_code == 404
    with app.app_context():
        user = db.session.query(User).filter_by(email="track@example.com").one()
        assert track_delivery(user, "NO-SUCH-ORDER")["code"] == "NOT_FOUND"


def test_human_support_handoff_creates_honest_queue_ticket(client, app):
    with app.app_context():
        _make_user("help@example.com")
    _login(client, "help@example.com")
    handoff = client.post(
        "/api/v1/ai/support/handoff",
        json={"message": "My delivery has not arrived yet."},
    )
    assert handoff.status_code == 200, handoff.get_json()
    body = handoff.get_json()["data"]
    assert body["status"] == "TICKET_CREATED"
    assert body["queue_status"] == "WAITING_FOR_AGENT"
    assert body["agent_available"] is False
    # A second identical request reuses the ticket instead of duplicating.
    again = client.post(
        "/api/v1/ai/support/handoff",
        json={"message": "My delivery has not arrived yet."},
    ).get_json()["data"]
    assert again["ticket_id"] == body["ticket_id"]
    status = client.get(f"/api/v1/ai/support/status/{body['ticket_id']}")
    assert status.status_code == 200
    assert status.get_json()["data"]["status"] == "WAITING_FOR_AGENT"
    with app.app_context():
        assert db.session.query(SupportConversation).count() == 1
