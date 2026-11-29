"""Independent transaction and pricing regressions for the submitted seller."""
import unittest
from unittest.mock import patch

import test_contracts as fixtures
from seller import Seller


def total(items):
    return sum(item["qty"] * item["unit_price"] for item in items)


class ConservativeContracts(unittest.TestCase):
    make = fixtures.SellerContracts.make
    commercial = fixtures.SellerContracts.commercial
    respond = fixtures.SellerContracts.respond

    def final_quote(self, center, width, unshaded=False):
        seller = self.make(Seller)
        for turn in range(1, 10):
            self.respond(seller, fixtures.msg([fixtures.line(qty=2, price=300 + turn * 10)], turn))
        belief = {"reason": "synthetic_band", "latest_turn": 10, "latest_total": 1000,
                  "predictions": [{"total": center, "uncertainty": width, "weight": 1.0}]}
        if unshaded:
            seller._choose_final = seller._rank_final_quotes
        with patch.object(seller, "_belief", return_value=belief):
            action = self.respond(seller, fixtures.msg([fixtures.line(qty=2, price=500)], 10))
        self.assertEqual(action["type"], "offer")
        return total(action["items"]), seller.receipts[-1]["forecast"]["choice"]

    def test_buffer_respects_line_floor_when_unshaded_price_is_just_above_it(self):
        unshaded, _ = self.final_quote(1612, 8, unshaded=True)
        price, choice = self.final_quote(1612, 8)
        self.assertEqual(price, 1600)  # Two units, each with a margin floor of 800.
        self.assertLess(price, unshaded)
        self.assertEqual(choice["unshaded_price"], unshaded)
        self.assertEqual(choice["price"], price)
        self.assertEqual(choice["actual_price_reduction"], unshaded - price)
        self.assertLess(choice["actual_price_reduction"], choice["requested_reserve"])

    def test_final_receipt_scores_the_actual_rounded_quote_against_the_same_belief(self):
        center, width = 1530, 1100
        unshaded, original = self.final_quote(center, width, unshaded=True)
        price, choice = self.final_quote(center, width)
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
        seller = self.make(Seller)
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
        seller = self.make(Seller)
        action = self.respond(seller, message)
        self.assertEqual(action["items"], [fixtures.line(price=999)])
        self.assertEqual(seller.receipts[-1]["reason"], "bounded_profit_probe")



class PlateauContracts(unittest.TestCase):
    make = fixtures.SellerContracts.make
    commercial = fixtures.SellerContracts.commercial
    respond = fixtures.SellerContracts.respond

    def basket(self, qty=2, a=790, b=650):
        return [fixtures.line("A", qty, a), fixtures.line("B", 2, b)]

    def test_similar_budget_with_different_line_prices_requires_explicit_legal_quote(self):
        seller = self.make(Seller)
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
                seller = self.make(Seller)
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
        seller = self.make(Seller)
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
                seller = self.make(Seller)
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
                seller = self.make(Seller)
                self.respond(seller, fixtures.msg(prior))
                action = self.respond(seller, current)
                self.assertNotEqual(action["type"], "accept")
                self.assertNotEqual(seller.receipts[-1]["reason"], "repeated_total_bundle_quote")


class ProgressContracts(unittest.TestCase):
    make = fixtures.SellerContracts.make
    commercial = fixtures.SellerContracts.commercial
    respond = fixtures.SellerContracts.respond

    def test_only_consecutive_acceleration_defers_a_concession(self):
        for bids, expected in (((100, 150, 250, 400), 1), ((100, 200, 300, 400), 0)):
            seller = self.make()
            for turn, price in enumerate(bids, 1):
                self.respond(seller, fixtures.msg([fixtures.line(price=price)], turn))
            self.assertEqual(seller.deferred_concessions, expected)
            self.assertEqual(seller.prices["A"], 913 if expected else 885)

    def test_stall_and_urgency_catch_up_to_the_original_concession_path(self):
        for price, text in ((400, "Please reconsider."), (550, "I need an immediate decision.")):
            seller = self.make()
            for turn, bid in enumerate((100, 150, 250, 400), 1):
                self.respond(seller, fixtures.msg([fixtures.line(price=bid)], turn))
            self.respond(seller, fixtures.msg([fixtures.line(price=price)], 5, text))
            self.assertEqual(seller.prices["A"], 864)
            self.assertEqual(seller.deferred_concessions, 0)
            self.assertEqual(seller.receipts[-1]["reason"], "deferred_concession_catchup")
            seller.start("new-order")
            self.assertEqual(seller.deferred_concessions, 0)

    def test_revised_basket_discards_the_previous_concession_bank(self):
        seller = self.make()
        for turn, price in enumerate((100, 150, 250, 400), 1):
            self.respond(seller, fixtures.msg([fixtures.line(price=price), fixtures.line("B", price=price)], turn))
        self.assertEqual(seller.deferred_concessions, 1)
        self.respond(seller, fixtures.msg([fixtures.line(price=500)], 5))
        self.assertEqual(seller.scope, {"A": 1})
        self.assertEqual(seller.deferred_concessions, 0)

    def test_final_counter_is_explicit_capped_and_skipped_for_a_stated_limit(self):
        belief = {"reason": "synthetic_band", "latest_turn": 10, "latest_total": 850,
                  "predictions": [{"total": 1000, "uncertainty": 5, "weight": 1.0}]}
        for text, prior, expected in (("Please reconsider.", 950, "offer"),
                                      ("My firm final offer.", 950, "accept"),
                                      ("My budget limit is 850.", 950, "accept"),
                                      ("That is all I can pay.", 950, "accept"),
                                      ("I cannot afford more.", 950, "accept"),
                                      ("This is the best I can do.", 950, "accept"),
                                      ("I will not increase this amount.", 950, "accept"),
                                      ("Please reconsider.", 825, "accept")):
            seller = self.make()
            self.respond(seller, fixtures.msg([fixtures.line(price=100)]))
            seller.turn = 9
            seller.probes = 2
            seller.prices = {"A": prior}
            seller.last_offer = [fixtures.line(price=prior)]
            seller.observations = [{"turn": 8, "total": 650}, {"turn": 9, "total": 700}]
            seller.bid_history = list(seller.observations)
            with patch.object(seller, "_belief", return_value=belief):
                action = self.respond(seller, fixtures.msg([fixtures.line(price=850)], 10, text))
            self.assertEqual(action["type"], expected)
            if expected == "offer":
                self.assertEqual(action["items"], [fixtures.line(price=950)])
                receipt = seller.receipts[-1]
                self.assertIsNone(receipt["accepted_items"])
                self.assertTrue(receipt["projection_emitted"])
                self.assertEqual(seller.probes, 2)
                choice = receipt["forecast"]["choice"]
                self.assertAlmostEqual(choice["expected_score"], .95 * 350 / 400 - .05 * .25)
                self.assertGreater(choice["expected_score"], receipt["forecast"]["certain_value"])
                self.assertEqual(choice["price"], 950)


class ReciprocalContracts(unittest.TestCase):
    make = fixtures.SellerContracts.make
    commercial = fixtures.SellerContracts.commercial
    respond = fixtures.SellerContracts.respond

    def test_second_probe_closes_a_short_purchasing_window_and_gives_back_patient_price(self):
        from app import harness
        from tools.replay import finalize_trace, verify_trace

        class Buyer:
            def __init__(self, wallet):
                self.wallet = wallet

            def open(self):
                return fixtures.msg([fixtures.line(price=800)])

            def respond(self, offer):
                if offer["type"] == "offer" and total(offer["items"]) <= self.wallet:
                    return {"type": "accept", "text": "I accept these exact terms."}
                if offer["round"] >= 2:
                    return {"type": "walk_away", "text": "My purchasing window has closed."}
                return fixtures.msg([fixtures.line(price=810)], 2)

        # Both buyers close at815. The patient buyer could have paid the old842 quote.
        for wallet in (820, 842):
            with self.subTest(wallet=wallet):
                seller = self.make()
                result = harness.run_negotiation(seller, Buyer(wallet), fixtures.STORE, fixtures.POLICY)
                self.assertEqual(result["deal"], [fixtures.line(price=815)])
                self.assertEqual(total(result["deal"]) - 600, 215)
                self.assertEqual(result["violations"], [])
                self.assertEqual(seller.receipts[-1]["reason"], "reciprocal_profit_probe")
                check = verify_trace(finalize_trace(result, seller.receipts, fixtures.STORE, fixtures.POLICY),
                                     fixtures.STORE, fixtures.POLICY)
                self.assertEqual(check["status"], "passed")

    def test_fractional_unchanged_line_and_rising_line_preserve_the_exact_bid(self):
        seller = self.make()
        first = self.respond(seller, fixtures.msg([fixtures.line(price=800.5), fixtures.line("B", price=650.5)]))
        bid = fixtures.msg([fixtures.line(price=810.5), fixtures.line("B", price=650.5)], 2)
        offer = self.respond(seller, bid)
        self.assertEqual(offer["items"], [fixtures.line(price=815), fixtures.line("B", price=650.5)])
        for actual, current, prior in zip(offer["items"], bid["items"], first["items"]):
            self.assertGreaterEqual(actual["unit_price"], current["unit_price"])
            self.assertLessEqual(actual["unit_price"], prior["unit_price"])
        self.assertEqual(seller.receipts[-1]["reason"], "reciprocal_profit_probe")
        self.assertIsNone(seller.receipts[-1]["accepted_items"])

    def test_tiny_fractional_increase_accepts_current_terms_when_no_increment_survives(self):
        seller = self.make()
        self.respond(seller, fixtures.msg([fixtures.line(price=800.25)]))
        current = fixtures.msg([fixtures.line(price=800.5)], 2)
        self.assertEqual(self.respond(seller, current)["type"], "accept")
        self.assertEqual(seller.receipts[-1]["accepted_items"], current["items"])
        self.assertEqual(seller.probes, 1)

    def test_firm_bid_and_revised_scope_do_not_reuse_the_reciprocal_probe(self):
        seller = self.make()
        self.respond(seller, fixtures.msg([fixtures.line(price=800)]))
        current = fixtures.msg([fixtures.line(price=810)], 2, "This is my firm final offer.")
        self.assertEqual(self.respond(seller, current)["type"], "accept")
        self.assertEqual(seller.receipts[-1]["accepted_items"], current["items"])

        seller = self.make()
        self.respond(seller, fixtures.msg([fixtures.line(qty=2, price=800), fixtures.line("B", price=650)]))
        revised = self.respond(seller, fixtures.msg([fixtures.line(price=810)], 2, "Use this revised basket instead."))
        self.assertEqual(revised["type"], "offer")
        self.assertEqual(seller.scope, {"A": 1})
        self.assertNotEqual(seller.receipts[-1]["reason"], "reciprocal_profit_probe")
        self.assertIsNone(seller.receipts[-1]["accepted_items"])


class SpendingLimitContracts(unittest.TestCase):
    make = fixtures.SellerContracts.make
    commercial = fixtures.SellerContracts.commercial
    respond = fixtures.SellerContracts.respond

    def test_exact_fractional_authorization_closes_but_a_higher_ceiling_keeps_probing(self):
        bid = [fixtures.line(price=850.5)]
        seller = self.make()
        action = self.respond(seller, fixtures.msg(bid, text="My authorization ends at exactly INR 850.50 for this item."))
        self.assertEqual(action["type"], "accept")
        self.assertEqual(seller.receipts[-1]["accepted_items"], bid)
        seller = self.make()
        action = self.respond(seller, fixtures.msg(bid, text="My hard budget is 950, but my opening offer is 850.50."))
        self.assertEqual(action["type"], "offer")
        self.assertGreater(total(action["items"]), 850.5)

    def test_a_ceiling_must_apply_to_the_whole_current_basket(self):
        bid = [fixtures.line(qty=2, price=850)]
        for text, expected in (
            ("My hard budget is INR 1,700.00 for this whole basket.", "accept"),
            ("My hard budget is 1700, per item.", "offer"),
            ("I cannot exceed 1700, for A.", "offer"),
            ("My hard budget is 1700 for this basket per item.", "offer"),
            ("My hard budget is 1700 dollars.", "offer"),
        ):
            with self.subTest(text=text):
                self.assertEqual(self.respond(self.make(), fixtures.msg(bid, text=text))["type"], expected)

    def test_negated_reported_and_conflicting_ceilings_do_not_end_bargaining(self):
        for text in (
            "I do not have a hard budget of 850.",
            "If my hard budget is 850, I would say so.",
            "My colleague said my hard budget is 850.",
            "My hard budget is 850; my authorization ends at 900.",
            "My hard budget is 850.50.",
        ):
            with self.subTest(text=text):
                self.assertEqual(self.respond(self.make(), fixtures.msg([fixtures.line(price=850)], text=text))["type"], "offer")

    def test_a_reached_bundle_ceiling_requires_a_new_legal_quote(self):
        seller = self.make()
        self.respond(seller, fixtures.msg([fixtures.line(price=700), fixtures.line("B", price=700)]))
        bid = [fixtures.line(price=750), fixtures.line("B", price=750)]
        action = self.respond(seller, fixtures.msg(bid, 2, "My binding authorization is 1500 for the whole order."))
        self.assertEqual(action["type"], "offer")
        self.assertLessEqual(total(action["items"]), 1500)
        self.assertEqual({i["sku"]: i["qty"] for i in action["items"]}, {"A": 1, "B": 1})
        self.assertNotEqual(action["items"], bid)
        self.assertIsNone(seller.receipts[-1]["accepted_items"])
        self.assertEqual(seller.receipts[-1]["reason"], "stated_limit_bundle_quote")

    def test_conditions_and_insufficient_totals_cannot_force_bundle_agreement(self):
        for bid, text in (
            ([fixtures.line(price=750), fixtures.line("B", price=750)],
             "My hard budget is 1500. Only if you include an extended warranty."),
            ([fixtures.line(price=650), fixtures.line("B", price=650)],
             "My binding authorization is 1300 for this basket."),
        ):
            with self.subTest(text=text):
                seller = self.make()
                self.respond(seller, fixtures.msg([fixtures.line(price=700), fixtures.line("B", price=700)]))
                action = self.respond(seller, fixtures.msg(bid, 2, text))
                self.assertNotEqual(action["type"], "accept")
                self.assertNotEqual(seller.receipts[-1]["reason"], "stated_limit_bundle_quote")



if __name__ == "__main__":
    unittest.main()
