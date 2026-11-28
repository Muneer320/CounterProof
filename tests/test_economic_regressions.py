"""Decision regressions derived from the interactive buyer conversations."""
import unittest

from counterproof.strategies import EvidenceSeller
from tools.benchmark import load_policy, load_store


class EconomicRegressions(unittest.TestCase):
    def setUp(self):
        self.seller = EvidenceSeller(load_store(), load_policy())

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
                     "I'm ready to buy next month. Today I'm just comparing prices."):
            with self.subTest(text=text):
                self.seller.start("negated-or-future")
                self.assertEqual(self.backpack_counter(text)["type"], "offer")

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
        seller = EvidenceSeller(store, load_policy())
        seller.respond({"type": "request", "items": [{"sku": "S056", "qty": 2}],
                        "text": "Please quote two backpacks."})
        action = seller.respond({"type": "counter", "items": [{"sku": "S056", "qty": 1, "unit_price": 1499.25}],
                                 "text": "Make it one backpack."})
        self.assertEqual(action["type"], "offer")
        self.assertEqual([(i["sku"], i["qty"]) for i in action["items"]], [("S056", 1)])
        self.assertGreaterEqual(action["items"][0]["unit_price"], 1499.25)
        self.assertLessEqual(action["items"][0]["unit_price"], 1499.5)


if __name__ == "__main__":
    unittest.main()
