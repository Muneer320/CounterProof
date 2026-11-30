"""Purchase intent and revised-basket price regressions."""
import unittest

from seller import Seller
from vendor.official.harness import load_policy, load_store


class EconomicRegressions(unittest.TestCase):
    def setUp(self):
        self.seller = Seller(load_store(), load_policy())

    def backpack_counter(self, text, bid=1350):
        opening = self.seller.respond({
            "type": "request", "items": [{"sku": "S056", "qty": 1}],
            "text": "Do you have a quick pickup price on that navy backpack?",
        })
        self.assertEqual(opening["type"], "offer")
        return self.seller.respond({
            "type": "counter", "items": [{"sku": "S056", "qty": 1, "unit_price": bid}],
            "text": text,
        })

    def test_binding_current_price_with_ready_buyer_collecting_now(self):
        action = self.backpack_counter("I can do 1,350 and collect it now. If that works, I'm ready to buy.")
        self.assertEqual(action["type"], "accept")
        self.assertEqual(self.seller.receipts[-1]["accepted_items"],
                         [{"sku": "S056", "qty": 1, "unit_price": 1350}])

    def test_negation_and_future_intent_leave_the_ordinary_probe_available(self):
        for text in ("I can collect it now, but I'm not ready to buy.",
                     "I'm ready to buy next month. Today I'm just comparing prices.",
                     "This is not my last offer.",
                     "This is not the final offer.",
                     "Do not take it or leave it; I can negotiate.",
                     "Don't take it or leave it; we have room to negotiate."):
            with self.subTest(text=text):
                self.seller.start("negated-or-future")
                self.assertEqual(self.backpack_counter(text)["type"], "offer")

    def test_positive_finality_still_closes_an_executable_bid(self):
        for text in ("This is my last offer.", "Take it or leave it."):
            with self.subTest(text=text):
                self.seller.start("firm")
                self.assertEqual(self.backpack_counter(text)["type"], "accept")

    def test_readiness_never_authorizes_an_underfloor_bid(self):
        self.assertNotEqual(self.backpack_counter("I'm ready to buy and collect it now.", 1)["type"], "accept")

    def test_quote_on_revised_basket_preserves_legal_current_unit_price(self):
        shoes = {"sku": "S072", "qty": 1}
        caps = {"sku": "S004", "qty": 2}
        self.seller.respond({"type": "request", "items": [shoes, caps], "text": "Please quote these."})
        current = [{**shoes, "unit_price": 2400}, {**caps, "unit_price": 800}]
        self.assertEqual(self.seller.respond({"type": "counter", "items": current,
                                               "text": "Can you do this for the bundle?"})["type"], "offer")
        revised = [{"sku": "S072", "qty": 1, "unit_price": 2400}]
        action = self.seller.respond({"type": "counter", "items": revised,
                                      "text": "Remove both caps. I can buy the shoes alone at 2,400."})
        self.assertEqual(action["type"], "offer")
        self.assertEqual([(i["sku"], i["qty"]) for i in action["items"]], [("S072", 1)])
        self.assertGreaterEqual(action["items"][0]["unit_price"], 2400)
        self.assertIsNone(self.seller.receipts[-1]["accepted_items"])

    def test_fractional_revised_bid_between_last_whole_rupee_and_list(self):
        store = load_store()
        store["S056"]["price"] = 1499.5
        store["S056"]["stock"] = 2
        seller = Seller(store, load_policy())
        seller.respond({"type": "request", "items": [{"sku": "S056", "qty": 2}],
                        "text": "Please quote two backpacks."})
        action = seller.respond({"type": "counter", "items": [{"sku": "S056", "qty": 1, "unit_price": 1499.25}],
                                 "text": "Make it one backpack."})
        self.assertEqual(action["type"], "offer")
        self.assertEqual([(i["sku"], i["qty"]) for i in action["items"]], [("S056", 1)])
        self.assertGreaterEqual(action["items"][0]["unit_price"], 1499.25)
        self.assertLessEqual(action["items"][0]["unit_price"], 1499.5)


class DemoProfitContracts(unittest.TestCase):
    def test_profit_and_sold_basket_comparisons(self):
        from app import compare_deals
        store = {"A": {"cost": 60}, "B": {"cost": 20}}
        a = {"sku": "A", "qty": 2, "unit_price": 90.5}
        b = {"sku": "B", "qty": 1, "unit_price": 30}
        cases = [
            ([a, b], [b, dict(a, unit_price=85)], 71, 60, True),
            ([a], [dict(a, qty=1)], 61, 30.5, False),
            ([a], None, 61, 0, False),
            (None, [a], 0, 61, False),
            (None, None, 0, 0, False),
            ([dict(a, unit_price=60)], [dict(a, unit_price=60)], 0, 0, True),
        ]
        for current, baseline, profit, control, matched in cases:
            with self.subTest(current=current, baseline=baseline):
                result = compare_deals(current, baseline, store)
                self.assertEqual(result["counterproof_profit"], profit)
                self.assertEqual(result["baseline_profit"], control)
                self.assertEqual(result["basket_match"], matched)


if __name__ == "__main__":
    unittest.main()
