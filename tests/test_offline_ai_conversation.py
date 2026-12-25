"""Conversation Intelligence, Context Memory, Diversity & Reasoning regression tests.

Covers the exact A-F scenario, bilingual EN/BN/Banglish multi-turn context,
memory recall, explain_more, ordinal references, cross-user session isolation,
AnswerQualityValidator duplicate-fallback rewriting, and optional local LLM hook.
"""

from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load_offline_package():
    if "app.ai.offline" in sys.modules:
        return sys.modules["app.ai.offline"]
    for name, path in (("app", ROOT / "app"), ("app.ai", ROOT / "app" / "ai")):
        if name not in sys.modules:
            pkg = types.ModuleType(name)
            pkg.__path__ = [str(path)]
            sys.modules[name] = pkg
    spec = importlib.util.spec_from_file_location(
        "app.ai.offline",
        ROOT / "app" / "ai" / "offline" / "__init__.py",
        submodule_search_locations=[str(ROOT / "app" / "ai" / "offline")],
    )
    mod = importlib.util.module_from_spec(spec)
    sys.modules["app.ai.offline"] = mod
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


offline = _load_offline_package()


class _FakeUser:
    def __init__(self, user_id: int, role: str = "customer"):
        self.id = user_id
        self.role = role
        self.seller_profile = None


class _DisposableDb:
    def __init__(self):
        self.products = [
            {"id": 1, "name": "Chinigura Polao Rice 2kg", "category": "Rice", "shop_name": "Dhaka Fresh Haat", "price": "280.00", "stock": 40, "rating": 4.8, "available": True},
            {"id": 2, "name": "Miniket Rice 5kg", "category": "Rice", "shop_name": "Bogra Agro Mart", "price": "340.00", "stock": 25, "rating": 4.7, "available": True},
            {"id": 3, "name": "Basmati Mini Pack 1kg", "category": "Rice", "shop_name": "Dhaka Fresh Haat", "price": "210.00", "stock": 18, "rating": 4.9, "available": True},
            {"id": 4, "name": "Deshi Red Onions 5kg", "category": "Vegetables", "shop_name": "Dhaka Fresh Haat", "price": "390.00", "stock": 20, "rating": 4.6, "available": True},
        ]
        self.orders = [
            {"order_number": "NH-1001", "owner_id": 10, "status": "shipped", "delivery_status": "in_transit", "total": "670.00"},
        ]

    def search_products(self, *, query="", max_price=None, in_stock_only=True, out_of_stock_only=False, sort_by="featured", limit=6):
        rows = list(self.products)
        if in_stock_only:
            rows = [p for p in rows if p["stock"] > 0 and p["available"]]
        if max_price is not None:
            rows = [p for p in rows if Decimal(p["price"]) <= Decimal(str(max_price))]
        if query:
            q = query.lower()
            rows = [p for p in rows if q in p["name"].lower() or q in p["category"].lower() or q in p["shop_name"].lower()]
        if sort_by == "price_asc":
            rows.sort(key=lambda p: Decimal(p["price"]))
        return {"products": rows[:limit]}

    def search_shops(self, *, query="", limit=5):
        q = query.lower()
        shops: dict[str, int] = {}
        matched = []
        for p in self.products:
            if not p["available"]:
                continue
            if not q or q in p["shop_name"].lower() or q in p["name"].lower() or q in p["category"].lower():
                shops[p["shop_name"]] = shops.get(p["shop_name"], 0) + 1
                matched.append(p)
        return {
            "shops": [{"store_name": name, "product_count": count} for name, count in shops.items()][:limit],
            "products": matched[:limit],
        }

    def get_stock_summary(self, *, user=None):
        return {"total_products": len(self.products), "in_stock_count": 4, "low_stock_count": 0, "out_of_stock_count": 0}

    def get_orders(self, *, user=None, order_number=None, limit=5):
        uid = getattr(user, "id", None)
        return {"orders": [o for o in self.orders if o["owner_id"] == uid and (not order_number or o["order_number"] == order_number)][:limit]}

    def get_promotions(self, *, limit=6):
        return {"promotions": []}


class TestOfflineAiConversation(unittest.TestCase):
    def setUp(self):
        self.db = _DisposableDb()
        self.orch = offline.OfflineAIOrchestrator(db_adapter=self.db)

    def test_scenario_a_to_f_exact_conversation(self):
        sid = "scenario_af"
        user = _FakeUser(10)

        a = self.orch.process_offline_turn("What is Bangladesh?", user=user, session_id=sid)
        self.assertTrue(a["handled_offline"])
        self.assertEqual(a["reasoning_layer"], "local_reference_rag")
        self.assertEqual(a["knowledge_source"], "local_reference")
        self.assertIn("Dhaka", a["answer"])

        b = self.orch.process_offline_turn("What is artificial intelligence?", user=user, session_id=sid)
        self.assertTrue(b["handled_offline"])
        self.assertEqual(b["reasoning_layer"], "local_reference_rag")
        self.assertNotEqual(a["answer"], b["answer"])
        self.assertIn("artificial intelligence", b["answer"].lower())

        c = self.orch.process_offline_turn("Why is the sky blue?", user=user, session_id=sid)
        self.assertTrue(c["handled_offline"])
        self.assertEqual(c["reasoning_layer"], "local_reference_rag")
        self.assertIn("scatter", c["answer"].lower())
        self.assertEqual(len({a["answer"], b["answer"], c["answer"]}), 3)

        d = self.orch.process_offline_turn("Find rice under 350 taka.", user=user, session_id=sid)
        self.assertTrue(d["handled_offline"])
        self.assertEqual(d["intent"], "product_search")
        self.assertEqual(d["max_price"], "350.00")
        self.assertTrue(d["products"])
        self.assertTrue(all(Decimal(p["price"]) <= Decimal("350") for p in d["products"]))

        e = self.orch.process_offline_turn("Which shop sells it?", user=user, session_id=sid)
        self.assertTrue(e["handled_offline"])
        self.assertEqual(e["intent"], "shop_query")
        self.assertTrue(e["context_used"])
        self.assertTrue(e["shops"])
        self.assertIn("Dhaka Fresh Haat", [s["store_name"] for s in e["shops"]])

        f = self.orch.process_offline_turn("Show cheaper alternatives.", user=user, session_id=sid)
        self.assertTrue(f["handled_offline"])
        self.assertTrue(f["context_used"])
        self.assertTrue(f["products"])
        prices = [Decimal(p["price"]) for p in f["products"]]
        self.assertEqual(prices, sorted(prices))
        self.assertIn("Basmati Mini Pack", f["answer"])

    def test_bangla_and_banglish_multiturn_and_script_response(self):
        sid = "bn_multi"
        r1 = self.orch.process_offline_turn("বাংলাদেশ কী?", session_id=sid)
        self.assertTrue(r1["handled_offline"])
        self.assertTrue(any("\u0980" <= ch <= "\u09ff" for ch in r1["answer"]))

        r2 = self.orch.process_offline_turn("৩৫০ টাকার মধ্যে চাল দেখাও।", session_id=sid)
        self.assertTrue(r2["handled_offline"])
        self.assertEqual(r2["intent"], "product_search")
        self.assertTrue(any("\u0980" <= ch <= "\u09ff" for ch in r2["answer"]))

        r3 = self.orch.process_offline_turn("কোন দোকানে এটি পাওয়া যায়?", session_id=sid)
        self.assertTrue(r3["handled_offline"])
        self.assertEqual(r3["intent"], "shop_query")
        self.assertTrue(r3["context_used"])
        self.assertTrue(r3["shops"])

        bl = self.orch.process_offline_turn("akash nil keno", session_id="bl_1")
        self.assertTrue(bl["handled_offline"])
        self.assertEqual(bl["reasoning_layer"], "local_reference_rag")

    def test_memory_recall_explain_more_and_ordinals(self):
        sid = "ctx_ops"
        self.orch.process_offline_turn("What is artificial intelligence?", session_id=sid)
        more = self.orch.process_offline_turn("Tell me more about that.", session_id=sid)
        self.assertTrue(more["context_used"])
        self.assertIn("machine learning", more["answer"].lower())

        self.orch.process_offline_turn("Show products under 400.", session_id=sid)
        second = self.orch.process_offline_turn("Tell me more about the second one.", session_id=sid)
        self.assertTrue(second["context_used"])
        self.assertTrue(second["products"])

        recall = self.orch.process_offline_turn("What did I ask earlier?", session_id=sid)
        self.assertTrue(recall["context_used"])
        self.assertIn("artificial intelligence", recall["answer"].lower())

    def test_cross_user_session_isolation_and_clear(self):
        alice = _FakeUser(10)
        bob = _FakeUser(20)
        self.orch.process_offline_turn("Find rice under 350 taka.", user=alice, session_id="shared_sid")
        bob_follow = self.orch.process_offline_turn("Which shop sells it?", user=bob, session_id="shared_sid")
        # Bob must NOT inherit Alice's session state even with the same session_id string
        self.assertFalse(bob_follow["context_used"])

        self.orch.context.clear_session(10, "shared_sid")
        alice_after = self.orch.process_offline_turn("Which shop sells it?", user=alice, session_id="shared_sid")
        self.assertFalse(alice_after["context_used"])

    def test_answer_quality_validator_prevents_repeated_fallback(self):
        sid = "rep_guard"
        q1 = self.orch.process_offline_turn("Explain quantum chromodynamics gluon lattice", session_id=sid)
        q2 = self.orch.process_offline_turn("Explain medieval feudal manor taxation law", session_id=sid)
        q3 = self.orch.process_offline_turn("Explain cretaceous sauropod femur histology", session_id=sid)
        self.assertNotEqual(q1["answer"], q2["answer"])
        self.assertNotEqual(q2["answer"], q3["answer"])

        validator = offline.AnswerQualityValidator()
        nlu_res = self.orch.nlu.understand("Test")
        res = validator.validate(
            answer="Generic fallback text",
            nlu=nlu_res,
            answer_source="local_fallback",
            context_used=False,
            previous_fallback_hashes=[validator.signature("Generic fallback text")],
            handled_offline=False,
        )
        self.assertFalse(res["passed"])
        self.assertTrue(res["repeated_fallback"])
        self.assertIn("repetitive_fallback_detected", res["issues"])

    def test_local_llm_hook_and_graceful_fallback(self):
        def fake_llm(*, prompt: str, language: str, history: list) -> str:
            return f"Local LLM synthesis ({language}) for: {prompt}"

        with_llm = offline.OfflineAIOrchestrator(db_adapter=self.db, local_llm_callable=fake_llm)
        r = with_llm.process_offline_turn("Explain quantum chromodynamics gluon lattice", session_id="llm_1")
        self.assertTrue(r["handled_offline"])
        self.assertEqual(r["reasoning_layer"], "local_llm")
        self.assertTrue(r["local_llm_used"])
        self.assertIn("Local LLM synthesis", r["answer"])

        def failing_llm(*, prompt: str, language: str, history: list) -> str:
            raise RuntimeError("offline model crashed")

        broken_llm = offline.OfflineAIOrchestrator(db_adapter=self.db, local_llm_callable=failing_llm)
        rb = broken_llm.process_offline_turn("Explain quantum chromodynamics gluon lattice", session_id="llm_2")
        self.assertFalse(rb["local_llm_used"])
        self.assertNotIn("crashed", rb["answer"])


if __name__ == "__main__":
    unittest.main()
