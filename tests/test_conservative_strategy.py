"""Independent transaction and pricing regressions for the conservative sellers."""
import unittest
from unittest.mock import patch

import test_frontier_strategy as fixtures
from counterproof.adaptive import AdaptiveSeller
from counterproof.frontier import CurveSeller, DeadlineCurveSeller
from counterproof.proposals import ConservativeCurveSeller, ConservativeProbeSeller


def total(items):
    return sum(item["qty"] * item["unit_price"] for item in items)


class ConservativeContracts(unittest.TestCase):
    make = fixtures.FrontierContracts.make
    commercial = fixtures.FrontierContracts.commercial
    respond = fixtures.FrontierContracts.respond

    def final_quote(self, seller_class, center, width):
        seller = self.make(seller_class)
        for turn in range(1, 10):
            self.respond(seller, fixtures.msg([fixtures.line(qty=2, price=300 + turn * 10)], turn))
        belief = {"reason": "synthetic_band", "latest_turn": 10, "latest_total": 1000,
                  "predictions": [{"total": center, "uncertainty": width, "weight": 1.0}]}
        with patch.object(seller, "_belief", return_value=belief):
            action = self.respond(seller, fixtures.msg([fixtures.line(qty=2, price=500)], 10))
        self.assertEqual(action["type"], "offer")
        return total(action["items"]), seller.receipts[-1]["forecast"]["choice"]

    def test_buffer_respects_line_floor_when_unshaded_price_is_just_above_it(self):
        unshaded, _ = self.final_quote(CurveSeller, 1612, 8)
        for cls in (ConservativeCurveSeller, ConservativeProbeSeller, AdaptiveSeller):
            with self.subTest(cls=cls.__name__):
                price, choice = self.final_quote(cls, 1612, 8)
                self.assertEqual(price, 1600)  # Two units, each with a margin floor of 800.
                self.assertLess(price, unshaded)
                self.assertEqual(choice["unshaded_price"], unshaded)
                self.assertEqual(choice["price"], price)
                self.assertEqual(choice["actual_price_reduction"], unshaded - price)
                self.assertLess(choice["actual_price_reduction"], choice["requested_reserve"])

    def test_final_receipt_scores_the_actual_rounded_quote_against_the_same_belief(self):
        center, width = 1530, 1100
        unshaded, original = self.final_quote(CurveSeller, center, width)
        for cls in (ConservativeCurveSeller, ConservativeProbeSeller, AdaptiveSeller):
            with self.subTest(cls=cls.__name__):
                price, choice = self.final_quote(cls, center, width)
                self.assertLess(price, unshaded)
                self.assertEqual(choice["unshaded_price"], unshaded)
                self.assertEqual(choice["price"], price)
                # Single uniform band; this price exceeds the last bid of 1,000.
                q = .95 * (center + width - price) / (2 * width)
                expected = q * (price - 1200) / 800 - (1 - q) * .25
                self.assertGreater(q, original["modeled_support"])
                self.assertAlmostEqual(choice["modeled_support"], q)
                self.assertAlmostEqual(choice["expected_score"], expected)

    def test_larger_probe_preserves_the_current_bid_and_the_previous_ask(self):
        for cls in (ConservativeCurveSeller, ConservativeProbeSeller, AdaptiveSeller):
            with self.subTest(cls=cls.__name__):
                seller = self.make(cls)
                opening = self.respond(seller, fixtures.msg([fixtures.line(price=700)]))
                message = fixtures.msg([fixtures.line(price=850.5)], 2)
                action = self.respond(seller, message)
                self.assertEqual(action["type"], "offer")
                self.assertGreater(total(action["items"]), total(message["items"]))
                self.assertLessEqual(total(action["items"]), total(opening["items"]))
                self.assertEqual(action["items"], seller.last_offer)
                self.assertIsNone(seller.receipts[-1]["accepted_items"])

    def test_rounding_to_the_base_probe_price_keeps_the_original_reason(self):
        message = fixtures.msg([fixtures.line(price=998.9)])
        baseline = self.make(ConservativeCurveSeller)
        original = self.respond(baseline, message)
        self.assertEqual(original["items"], [fixtures.line(price=999)])
        self.assertEqual(baseline.receipts[-1]["reason"], "bounded_profit_probe")
        for cls in (ConservativeProbeSeller, AdaptiveSeller):
            with self.subTest(cls=cls.__name__):
                seller = self.make(cls)
                self.assertEqual(self.respond(seller, message), original)
                self.assertEqual(seller.receipts[-1]["reason"], baseline.receipts[-1]["reason"])

    def test_strict_deadline_accepts_only_the_exact_executable_current_bid(self):
        opening_items = [fixtures.line(qty=2, price=290), fixtures.line("B", price=390)]
        valid = [fixtures.line("B", price=620.25), fixtures.line(qty=2, price=850.5)]
        cases = (
            ("exact", fixtures.msg(valid, 10), "accept"),
            ("reduced", fixtures.msg([fixtures.line(price=850.5)], 10), "walk_away"),
            ("conditional", fixtures.msg(valid, 10, "Only if delivery is included."), "walk_away"),
            ("duplicate", fixtures.msg([valid[0], valid[0], valid[1]], 10), "walk_away"),
            ("below floor", fixtures.msg(opening_items, 10), "walk_away"),
            ("malformed", {"type": "counter", "round": 10, "items": "same as before"}, "walk_away"),
        )
        for name, current, outcome in cases:
            with self.subTest(name=name):
                seller = self.make(DeadlineCurveSeller)
                for turn in range(1, 10):
                    self.respond(seller, fixtures.msg(opening_items, turn))
                self.assertEqual(self.respond(seller, current)["type"], outcome)
                received = seller.receipts[-1]["accepted_items"]
                self.assertEqual(received, valid if outcome == "accept" else None)
                self.assertTrue(seller.finished)
                self.assertEqual(len(seller.receipts), 10)


class PlateauContracts(unittest.TestCase):
    make = fixtures.FrontierContracts.make
    commercial = fixtures.FrontierContracts.commercial
    respond = fixtures.FrontierContracts.respond

    def basket(self, qty=2, a=790, b=650):
        return [fixtures.line("A", qty, a), fixtures.line("B", 2, b)]

    def test_similar_budget_with_different_line_prices_requires_explicit_legal_quote(self):
        seller = self.make(AdaptiveSeller)
        self.respond(seller, fixtures.msg(self.basket()))
        current = fixtures.msg(list(reversed(self.basket(a=785, b=655))), 2)
        action = self.respond(seller, current)
        self.assertEqual(action["type"], "offer")
        receipt = seller.receipts[-1]
        self.assertEqual(receipt["reason"], "repeated_total_bundle_quote")
        self.assertIsNone(receipt["accepted_items"])
        self.assertEqual({i["sku"]: i["qty"] for i in action["items"]}, {"A": 2, "B": 2})
        self.assertNotEqual(sorted(action["items"], key=lambda i: i["sku"]),
                            sorted(current["items"], key=lambda i: i["sku"]))
        self.assertLessEqual(total(action["items"]), total(current["items"]))
        self.assertEqual(receipt["forecast"]["quoted_total"], total(action["items"]))

    def test_decimal_bundle_totals_include_the_exact_four_rupee_boundary(self):
        # Four units allow a change of four rupees from the previous total of 2,867.28.
        for b, qualifies in ((650.82, True), (650.83, False)):
            with self.subTest(b=b):
                seller = self.make(AdaptiveSeller)
                self.respond(seller, fixtures.msg(self.basket(a=785.00, b=648.64)))
                current = fixtures.msg(self.basket(a=784.82, b=b), 2)
                action = self.respond(seller, current)
                receipt = seller.receipts[-1]
                self.assertEqual(action["type"], "offer")
                self.assertIsNone(receipt["accepted_items"])
                self.assertEqual(receipt["reason"] == "repeated_total_bundle_quote", qualifies)
                if qualifies:
                    self.assertEqual(receipt["forecast"]["observed_total"], "2871.28")
                    self.assertLessEqual(total(action["items"]), 2871.28)

    def test_scope_change_discards_old_budget_even_when_the_total_matches(self):
        seller = self.make(AdaptiveSeller)
        # Both totals are 2,929. The buyer reduces A from two units to one
        # and doubles its price. The two baskets are not interchangeable.
        old = [fixtures.line("A", 2, 365), fixtures.line("B", 3, 733)]
        new = [fixtures.line("A", 1, 730), fixtures.line("B", 3, 733)]
        self.respond(seller, fixtures.msg(old))
        reduced = self.respond(seller, fixtures.msg(new, 2))
        self.assertEqual(reduced["type"], "offer")
        self.assertNotEqual(seller.receipts[-1]["reason"], "repeated_total_bundle_quote")
        self.assertEqual(seller.scope, {"A": 1, "B": 3})
        self.assertEqual([o["turn"] for o in seller.observations], [2])
        for turn in (3, 4):
            self.respond(seller, fixtures.msg(new, turn))
        self.assertIn("repeated_total_bundle_quote", [r["reason"] for r in seller.receipts[2:]])

    def test_noncomparable_or_conditional_preceding_bid_cannot_establish_a_plateau(self):
        lines = self.basket()
        cases = {
            "text condition": fixtures.msg(lines, 2, "Only if delivery is included."),
            "unrequested extra line": fixtures.msg(lines + [fixtures.line("Z", price=2)], 2),
            "impossible quantity": fixtures.msg(self.basket(qty=99), 2),
            "pending revision": {"type": "message", "text": "Actually remove A.", "round": 2},
        }
        for name, previous in cases.items():
            with self.subTest(name=name):
                seller = self.make(AdaptiveSeller)
                self.respond(seller, fixtures.msg(lines))
                self.respond(seller, previous)
                self.respond(seller, fixtures.msg(lines, 3))
                self.assertNotEqual(seller.receipts[-1]["reason"], "repeated_total_bundle_quote")

    def test_current_condition_and_unaffordable_total_cannot_trigger_a_plateau_quote(self):
        insufficient = self.basket(a=740, b=600)
        for prior, current in (
            (self.basket(), fixtures.msg(self.basket(), 2, "Only if delivery is included.")),
            (insufficient, fixtures.msg(insufficient, 2)),
            (self.basket(), fixtures.msg(self.basket(a=750, b=660), 2)),
        ):
            with self.subTest(current=current):
                seller = self.make(AdaptiveSeller)
                self.respond(seller, fixtures.msg(prior))
                action = self.respond(seller, current)
                self.assertNotEqual(action["type"], "accept")
                self.assertNotEqual(seller.receipts[-1]["reason"], "repeated_total_bundle_quote")


if __name__ == "__main__":
    unittest.main()
