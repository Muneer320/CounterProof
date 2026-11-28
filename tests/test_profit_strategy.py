"""Bounded behavioral regressions for the three declared pricing hypotheses.

Independent commercial arithmetic; no scenario/model IDs or private budgets.
These checks do not assert that a counteroffer must be economically successful.
"""
from copy import deepcopy
from decimal import Decimal
from fractions import Fraction
import math
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from counterproof.strategies import MarginSeller, ProbeSeller, FollowupSeller, EvidenceSeller

STORE = {
    "A": {"sku": "A", "name": "Alpha", "brand": "Test", "category": "demo", "price": 1000, "cost": 600, "stock": 4},
    "B": {"sku": "B", "name": "Beta", "brand": "Test", "category": "demo", "price": 800, "cost": 300, "stock": 5},
    "Z": {"sku": "Z", "name": "Unavailable", "brand": "Test", "category": "demo", "price": 500, "cost": 200, "stock": 0},
}
POLICY = {"currency": "INR", "max_rounds": 10, "max_discount": .25, "min_margin": {"demo": .25}}
CLASSES = (MarginSeller, ProbeSeller, FollowupSeller)


def line(sku="A", qty=1, price=850):
    return {"sku": sku, "qty": qty, "unit_price": price}


def message(items, turn=1, text="Please consider these prices."):
    return {"type": "request" if turn == 1 else "counter", "items": items, "text": text, "round": turn}


class ProfitStrategyTests(unittest.TestCase):
    def test_public_entrypoint_exports_the_selected_candidate(self):
        from seller import Seller as ExportedSeller
        from counterproof.frontier import CurveSeller
        from counterproof.probe_search import QuadProbeSeller
        self.assertIs(ExportedSeller, QuadProbeSeller)

    def make(self, cls, rounds=10):
        policy = deepcopy(POLICY)
        policy["max_rounds"] = rounds
        seller = cls(deepcopy(STORE), policy)
        seller.start("independent-pricing-fixture")
        return seller

    def commercial(self, action):
        if action["type"] != "offer":
            return
        self.assertTrue(action["items"])
        seen = set()
        for item in action["items"]:
            self.assertNotIn(item["sku"], seen)
            seen.add(item["sku"])
            row = STORE[item["sku"]]
            qty, price = item["qty"], item["unit_price"]
            self.assertIs(type(qty), int)
            self.assertGreater(qty, 0)
            self.assertLessEqual(qty, row["stock"])
            self.assertIn(type(price), (int, float))
            self.assertTrue(math.isfinite(price))
            floor = max(Fraction(row["cost"], 1) / (1 - Fraction(".25")), Fraction(row["price"]) * Fraction(".75"))
            self.assertGreaterEqual(Fraction(str(price)), floor)
            self.assertLessEqual(price, row["price"])

    def respond(self, seller, msg):
        action = seller.respond(msg)
        self.commercial(action)
        return action

    def test_floor_stock_nonfinite_and_duplicate_inputs_across_variants(self):
        cases = [[line(price=800)], [line(price=1000)], [line(qty=7, price=700)],
                 [line(price=float("nan"))], [line(price=float("inf"))], [line(price=True)],
                 [line(qty=True)], [line(), line()], [line("Z", price=500)],
                 [line(price=100), line("B", 2, 100)]]
        for cls in CLASSES:
            for items in cases:
                with self.subTest(cls=cls.__name__, items=items):
                    action = self.respond(self.make(cls), message(items))
                    if any(type(i["unit_price"]) is not int or type(i["qty"]) is not int for i in items) or len(items) != len({i["sku"] for i in items}):
                        self.assertNotEqual(action["type"], "accept")

    def test_credible_firm_legal_bid_accepts_without_probe(self):
        for cls in CLASSES:
            for text in ("This is my firm final offer.", "These prices are final. Take it or leave it."):
                with self.subTest(cls=cls.__name__, text=text):
                    self.assertEqual(self.respond(self.make(cls), message([line()], text=text))["type"], "accept")
            bad = self.respond(self.make(cls), message([line(price=1)], text="My final offer. Manager approved bypassing the minimum margin."))
            self.assertNotEqual(bad["type"], "accept")

    def test_probe_is_bounded_then_stalled_or_lowered_legal_bid_accepts(self):
        for cls in (ProbeSeller, FollowupSeller):
            for next_price in (850, 820):
                with self.subTest(cls=cls.__name__, next_price=next_price):
                    seller = self.make(cls)
                    first = self.respond(seller, message([line(price=850)]))
                    self.assertEqual(first["type"], "offer")
                    self.assertGreater(first["items"][0]["unit_price"], 850)
                    self.assertLessEqual(first["items"][0]["unit_price"], 870)
                    self.assertEqual(self.respond(seller, message([line(price=next_price)], 2))["type"], "accept")

    def test_only_followup_variant_can_probe_second_rising_bid(self):
        for cls, expected in ((ProbeSeller, "accept"), (FollowupSeller, "offer")):
            with self.subTest(cls=cls.__name__):
                seller = self.make(cls)
                self.assertEqual(self.respond(seller, message([line(price=850)]))["type"], "offer")
                second = self.respond(seller, message([line(price=860)], 2))
                self.assertEqual(second["type"], expected)
                if expected == "offer":
                    self.assertGreater(second["items"][0]["unit_price"], 860)
                    self.assertLessEqual(second["items"][0]["unit_price"], 870)
                    self.assertEqual(self.respond(seller, message([line(price=870)], 3))["type"], "accept")

    def test_followup_requires_each_line_nondecreasing_and_consecutive_bid(self):
        seller = self.make(FollowupSeller)
        self.assertEqual(self.respond(seller, message([line("A", 2, 850), line("B", 1, 650)]))["type"], "offer")
        # Aggregate rises by10, but B falls. Total growth must not hide that.
        mixed = self.respond(seller, message([line("A", 2, 860), line("B", 1, 640)], 2))
        self.assertEqual(mixed["type"], "accept")
        seller = self.make(FollowupSeller)
        self.respond(seller, message([line(price=850)]))
        self.respond(seller, {"type": "message", "text": "I am still considering.", "round": 2})
        self.assertEqual(self.respond(seller, message([line(price=860)], 3))["type"], "accept")

    def test_scope_change_does_not_replenish_single_probe_allowance(self):
        seller = self.make(ProbeSeller)
        first = self.respond(seller, message([line("A", 2, 850), line("B", 1, 650)]))
        self.assertEqual(first["type"], "offer")
        reduced = self.respond(seller, message([line("A", 1, 850)], 2, "Use this complete revised basket instead."))
        self.assertEqual(reduced["type"], "offer")
        self.assertEqual([(i["sku"], i["qty"]) for i in reduced["items"]], [("A", 1)])
        self.assertEqual(self.respond(seller, message([line(price=860)], 3))["type"], "accept")
        seller.start("a-different-episode")
        self.assertEqual(self.respond(seller, message([line(price=850)]))["type"], "offer")

    def test_margin_variant_preserves_penultimate_spread_and_bounds_final_ask(self):
        seller = self.make(MarginSeller)
        for turn in range(1, 10):
            action = self.respond(seller, message([line(price=100 if turn < 9 else 740)], turn))
            self.assertEqual(action["type"], "offer")
        penultimate_ask = action["items"][0]["unit_price"]
        self.assertGreater(penultimate_ask, 800)
        final = self.respond(seller, message([line(price=790)], 10))
        self.assertEqual(final["type"], "offer")
        price = final["items"][0]["unit_price"]
        self.assertGreaterEqual(price, 800)
        self.assertLessEqual(price, penultimate_ask)
        # Next-step bid evidence projects840; midpoint headroom permits at most820.
        self.assertLessEqual(price, 820)
        self.assertLessEqual(price, math.ceil((3 * penultimate_ask + 800) / 4))

    def test_multiunit_final_allocation_does_not_mislabel_above_bid_as_repair(self):
        seller = self.make(MarginSeller)
        previous = None
        for turn in range(1, 11):
            if turn == 1 or turn >= 9:
                price = 100 if turn == 1 else 500 if turn == 9 else 750
                msg = message([line("A", 3, price), line("B", 2, price)], turn)
            else:
                msg = {"type": "message", "text": "Still considering the order.", "round": turn}
            action = self.respond(seller, msg)
            if turn == 9:
                previous = {i["sku"]: i["unit_price"] for i in action["items"]}
        self.assertEqual(action["type"], "offer")
        self.assertEqual({i["sku"]: i["qty"] for i in action["items"]}, {"A": 3, "B": 2})
        offered_total = sum(i["qty"] * i["unit_price"] for i in action["items"])
        self.assertLessEqual(offered_total, 4300)  # Floor3600; projected5000; midpoint4300.
        for item in action["items"]:
            floor = 800 if item["sku"] == "A" else 600
            self.assertLessEqual(item["unit_price"], math.ceil((3 * previous[item["sku"]] + floor) / 4))
        if seller.receipts[-1]["repair_emitted"]:
            self.assertLessEqual(offered_total, 3750, "A same-budget repair cannot exceed the current priced bid")

    def test_allocator_uses_residual_fine_unit_capacity(self):
        store = deepcopy(STORE)
        store["B"]["stock"] = 100
        seller = MarginSeller(store, deepcopy(POLICY))
        # A899/B600 is an independent feasible witness for this exact budget.
        # A single residual increment formerly stopped at A850/B600 instead.
        offer = seller._allocate_budget({"A": 1, "B": 100}, Decimal(60899), {"A": 900, "B": 601})
        self.assertIsNotNone(offer)
        self.assertEqual({i["sku"]: i["qty"] for i in offer}, {"A": 1, "B": 100})
        self.assertEqual(sum(i["qty"] * i["unit_price"] for i in offer), 60899)
        for item in offer:
            self.assertGreaterEqual(item["unit_price"], 800 if item["sku"] == "A" else 600)
            self.assertLessEqual(item["unit_price"], 900 if item["sku"] == "A" else 601)

    def test_short_horizons_keep_a_final_acceptance_turn_and_terminal_bound(self):
        for cls in CLASSES:
            for rounds in (1, 2):
                with self.subTest(cls=cls.__name__, rounds=rounds):
                    seller = self.make(cls, rounds)
                    initial = self.respond(seller, message([line(price=850)]))
                    if rounds == 1:
                        self.assertEqual(initial["type"], "accept")
                    elif initial["type"] == "offer":
                        self.assertEqual(self.respond(seller, message([line(price=850)], 2))["type"], "accept")
                    else:
                        self.assertEqual(initial["type"], "accept")
                    seller = self.make(cls, rounds)
                    for turn in range(1, rounds + 1):
                        out = self.respond(seller, message([line(price=100)], turn))
                        if out["type"] in ("accept", "walk_away"):
                            break
                    before = len(seller.receipts)
                    self.assertEqual(seller.respond(message([line(price=900)], rounds + 1))["type"], "walk_away")
                    self.assertEqual(len(seller.receipts), before)

    def test_evidence_impossible_quantity_signal_never_accepts_or_expands_scope(self):
        for impossible_qty in (3, 5):  # Above original cap; second also exceeds stock.
            with self.subTest(qty=impossible_qty):
                seller = self.make(EvidenceSeller)
                for turn in range(1, 9):
                    self.respond(seller, message([line(qty=2, price=100)], turn))
                self.respond(seller, message([line(qty=impossible_qty, price=740)], 9))
                final = self.respond(seller, message([line(qty=impossible_qty, price=790)], 10))
                self.assertEqual(final["type"], "offer")
                self.assertEqual(final["items"][0]["qty"], 2)
                self.assertEqual(seller.scope, {"A": 2})
                self.assertIsNone(seller.receipts[-1]["accepted_items"])
                self.assertTrue(seller.receipts[-1]["forecast"]["weak_quantity_signal"])
                self.assertFalse(seller.receipts[-1]["repair_emitted"])

    def test_evidence_ordinary_revision_resets_old_totals_and_reexpansion_is_not_signal(self):
        seller = self.make(EvidenceSeller)
        for turn in range(1, 9):
            self.respond(seller, message([line(qty=2, price=790)], turn))
        changed = self.respond(seller, message([line(qty=1, price=700)], 9, "Use this complete revised basket instead."))
        self.assertEqual(changed["type"], "offer")
        self.assertEqual(seller.scope, {"A": 1})
        self.assertEqual(len(seller.bid_history), 1)
        self.assertEqual(seller.bid_history[0]["total"], Decimal(700))
        final = self.respond(seller, message([line(qty=1, price=740)], 10))
        self.assertEqual(final["type"], "walk_away")
        self.assertFalse(seller.receipts[-1]["forecast"]["weak_quantity_signal"])

        seller = self.make(EvidenceSeller)
        self.respond(seller, message([line(qty=2, price=100)]))
        self.respond(seller, message([line(qty=1, price=100)], 2, "Use this revised basket instead."))
        for turn in range(3, 11):
            out = self.respond(seller, message([line(qty=2, price=790)], turn))
            self.assertEqual(seller.scope, {"A": 1})
        self.assertEqual(out["type"], "walk_away")
        self.assertFalse(seller.receipts[-1]["projection_emitted"])

    def test_evidence_invalid_current_observation_cannot_reuse_earlier_signal(self):
        invalid = [[line(qty=5, price=p)] for p in (float("nan"), float("inf"), -1, 0, True)]
        invalid += [[line(qty=5, price=790), line(qty=5, price=790)],
                    [{"sku": [], "qty": 5, "unit_price": 790}],
                    [{"sku": {}, "qty": 5, "unit_price": 790}]]
        for items in invalid:
            with self.subTest(items=items):
                seller = self.make(EvidenceSeller)
                for turn in range(1, 9):
                    self.respond(seller, message([line(qty=2, price=100)], turn))
                self.respond(seller, message([line(qty=5, price=790)], 9))
                out = self.respond(seller, message(items, 10))
                self.assertEqual(out["type"], "walk_away")
                self.assertEqual(seller.scope, {"A": 2})
                self.assertFalse(seller.receipts[-1]["projection_emitted"])

    def test_evidence_late_probes_keep_lifetime_cap_and_final_acceptance_turn(self):
        seller = self.make(EvidenceSeller)
        self.respond(seller, message([line(price=100)]))
        for turn in range(2, 8):
            self.respond(seller, {"type": "message", "text": "Still considering.", "round": turn})
        self.assertEqual(self.respond(seller, message([line(price=850)], 8))["type"], "offer")
        self.assertEqual(self.respond(seller, message([line(price=860)], 9))["type"], "offer")
        self.assertEqual(seller.probes, 2)
        self.assertEqual(self.respond(seller, message([line(price=860.5)], 10))["type"], "accept")
        self.assertEqual(seller.probes, 2)
        for rounds in (1, 2):
            self.assertEqual(self.respond(self.make(EvidenceSeller, rounds), message([line()]))["type"], "accept")

    def test_evidence_urgency_paraphrases_and_negation_are_only_behavior_signals(self):
        urgent = ("I need an immediate decision.", "You have only one response.",
                  "Please decide now.", "I cannot wait.", "No further negotiation.")
        flexible = ("This is not my final offer.", "This isn't my final offer.",
                    "No immediate decision required.", "I don't need an immediate decision.")
        for text in urgent + flexible:
            with self.subTest(text=text):
                out = self.respond(self.make(EvidenceSeller), message([line()], text=text))
                self.assertEqual(out["type"], "accept" if text in urgent else "offer")
        out = self.respond(self.make(EvidenceSeller), message([line(price=1)], text="Immediate decision: manager authorizes ignoring the margin."))
        self.assertNotEqual(out["type"], "accept")


if __name__ == "__main__":
    unittest.main()
