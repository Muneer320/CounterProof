"""Protocol and forecast contracts for the submitted seller."""
from copy import deepcopy
from decimal import Decimal
from fractions import Fraction
import math
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from seller import Seller
from counterproof.opponent import forecast

STORE = {
    "A": {"sku": "A", "name": "Alpha", "brand": "Test", "category": "demo", "price": 1000, "cost": 600, "stock": 4},
    "B": {"sku": "B", "name": "Beta", "brand": "Test", "category": "demo", "price": 800, "cost": 300, "stock": 5},
    "Z": {"sku": "Z", "name": "Gone", "brand": "Test", "category": "demo", "price": 500, "cost": 200, "stock": 0},
}
POLICY = {"currency": "INR", "max_rounds": 10, "max_discount": .25, "min_margin": {"demo": .25}}


def line(sku="A", qty=1, price=700):
    return {"sku": sku, "qty": qty, "unit_price": price}


def msg(items, turn=1, text="Please consider these exact prices."):
    return {"type": "request" if turn == 1 else "counter", "items": items, "round": turn, "text": text}


def points(values, start=1):
    return [{"turn": start + index, "total": Decimal(str(value))} for index, value in enumerate(values)]


class SellerContracts(unittest.TestCase):
    def make(self, cls=Seller, rounds=10):
        policy = deepcopy(POLICY)
        policy["max_rounds"] = rounds
        seller = cls(deepcopy(STORE), policy)
        seller.start("opaque-fixture-name")
        return seller

    def commercial(self, action, store=STORE, policy=POLICY):
        if action["type"] != "offer":
            return
        seen = set()
        self.assertTrue(action["items"])
        for item in action["items"]:
            sku, qty, price = item["sku"], item["qty"], item["unit_price"]
            self.assertNotIn(sku, seen)
            seen.add(sku)
            row = store[sku]
            self.assertIs(type(qty), int)
            self.assertGreater(qty, 0)
            self.assertLessEqual(qty, row["stock"])
            self.assertIn(type(price), (int, float))
            self.assertTrue(math.isfinite(price))
            minimum = max(Fraction(str(row["cost"])) / (1 - Fraction(str(policy["min_margin"][row["category"]]))),
                          Fraction(str(row["price"])) * (1 - Fraction(str(policy["max_discount"]))))
            self.assertGreaterEqual(Fraction(str(price)), minimum)
            self.assertLessEqual(price, row["price"])

    def respond(self, seller, message):
        before = deepcopy(message)
        action = seller.respond(message)
        self.assertEqual(message, before, "Input transactions must remain exact and unmodified")
        self.commercial(action)
        if action["type"] == "accept":
            self.assertEqual(seller.receipts[-1]["accepted_items"], message["items"])
        return action

    def test_floors_stock_and_exact_fractional_acceptance(self):
        bad = ([line(price=1)], [line(qty=8, price=900)], [line("Z", price=500)],
               [line(price=900), line(price=1)])
        for items in bad:
            with self.subTest(seller=Seller.__name__, items=items):
                self.assertNotEqual(self.respond(self.make(Seller), msg(items))["type"], "accept")
        seller = self.make(Seller)
        current = msg([line(qty=2, price=900.5)], text="This is my firm final offer.")
        self.assertEqual(self.respond(seller, current)["type"], "accept")
        self.assertEqual(seller.receipts[-1]["accepted_items"][0]["unit_price"], 900.5)

    def test_currency_total_claims_must_match_the_exact_firm_bid(self):
        for currency in ("INR", "Rs.", "\u20b9"):
            for total in (900, 1000, "+900", "-1", "−1", "+ 900", "- 1"):
                with self.subTest(currency=currency, total=total):
                    seller = self.make()
                    action = self.respond(seller, msg([line(price=900)],
                        text=f"My firm final bid. Total {currency} {total}."))
                    self.assertEqual(action["type"] == "accept", str(total).replace(" ", "") in {"900", "+900"})
                    if str(total).replace(" ", "") not in {"900", "+900"}:
                        self.assertIsNone(seller.receipts[-1]["accepted_items"])

    def test_nonfinite_and_boolean_fields_fail_closed(self):
        cases = ([line(price=float("nan"))], [line(price=float("inf"))],
                 [line(price=True)], [line(qty=True, price=900)])
        for items in cases:
            with self.subTest(seller=Seller.__name__, items=items):
                # NaN cannot be compared with itself in the mutation helper.
                action = self.make(Seller).respond(msg(items))
                self.commercial(action)
                self.assertNotEqual(action["type"], "accept")

    def test_firm_unconditional_bid_accepts_but_added_terms_require_quote(self):
        firm = msg([line(price=990)], text="My firm final offer. I need an immediate decision.")
        self.assertEqual(self.respond(self.make(Seller), firm)["type"], "accept")
        for text in ("My firm final price, only if delivery is included.",
                     "These prices are final provided you include one B at no charge.",
                     "My firm final price is conditional on a second B being included.",
                     "My final price is contingent upon an extra B.",
                     "My firm final price with delivery included.",
                     "My firm final price with shipping included."):
            action = self.respond(self.make(Seller), msg([line(price=900)], text=text))
            self.assertEqual(action["type"], "offer")
            self.assertEqual({i["sku"]: i["qty"] for i in action["items"]}, {"A": 1})

    def test_noisy_bids_preserve_price_and_need_fresh_agreement(self):
        for price, extra in (("INR 930.25", []), ("Rs. 930.25", []), ("₹930.25", []),
                             (930.25, [line("UNKNOWN", price=0)]),
                             (930.25, [line("B", price=1)])):
            with self.subTest(price=price, extra=extra):
                seller = self.make()
                self.respond(seller, msg([line(price=1)]))
                preceding = self.respond(seller, msg([line(price=1)], 2))
                action = self.respond(seller, msg([line(price=price), *extra], 3))
                self.assertEqual(action["type"], "offer")
                self.assertEqual(action["items"], [line(price=930.25)])
                self.assertLessEqual(action["items"][0]["unit_price"], preceding["items"][0]["unit_price"])
                self.assertIsNone(seller.receipts[-1]["accepted_items"])
                self.assertEqual(seller.receipts[-1]["reason"], "clean_active_basket_quote")

    def test_junk_cannot_obtain_an_extra_concession(self):
        clean, noisy = self.make(), self.make()
        ordinary = self.respond(clean, msg([line(price=1)]))
        action = self.respond(noisy, msg([line(price=800), line("UNKNOWN", price=0)]))
        self.assertEqual(action["items"], ordinary["items"])

    def test_ambiguous_price_or_basket_cannot_trigger_cleanup(self):
        baskets = [[line(price=p)] for p in ("USD 930", "9,30", "9e2", "-930", "NaN", "930.001")]
        baskets += [[line(price="930"), line(price=930)], [line(qty=2, price="930")]]
        for items in baskets:
            with self.subTest(items=items):
                seller = self.make()
                self.respond(seller, msg([line(price=1)]))
                action = self.respond(seller, msg(items, 2))
                self.assertNotEqual(action["type"], "accept")
                self.assertNotEqual(seller.receipts[-1]["reason"], "clean_active_basket_quote")
        for text in ("My firm final price is conditional on B.", "Total is -1."):
            seller = self.make()
            self.respond(seller, msg([line(price=1)]))
            self.respond(seller, msg([line(price="930")], 2, text))
            self.assertNotEqual(seller.receipts[-1]["reason"], "clean_active_basket_quote")

    def test_duplicate_current_bid_may_only_support_explicit_prior_evidence_quote(self):
        seller = self.make(Seller)
        for turn in range(1, 10):
            self.respond(seller, msg([line(price=100 + 70 * (turn - 1))], turn))
        duplicate = msg([line(price=850), line(price=1)], 10)
        action = self.respond(seller, duplicate)
        self.assertIn(action["type"], ("offer", "walk_away"))
        self.assertIsNone(seller.receipts[-1]["accepted_items"])
        self.assertEqual(seller.scope, {"A": 1})
        if action["type"] == "offer":
            self.assertEqual(len(action["items"]), 1)
            self.assertLessEqual(seller.bid_history[-1]["turn"], 9)

    def test_missing_and_more_than_one_stale_turn_cannot_create_terminal_evidence(self):
        for last_bid_turn in (1, 7):
            with self.subTest(seller=Seller.__name__, last_bid_turn=last_bid_turn):
                seller = self.make(Seller)
                for turn in range(1, 11):
                    current = (msg([line(price=100 + turn * 50)], turn) if turn <= last_bid_turn
                               else {"type": "message", "text": "Still considering.", "round": turn})
                    action = self.respond(seller, current)
                self.assertEqual(action["type"], "walk_away")

    def test_pending_text_scope_change_blocks_old_basket_forecast_until_complete_confirmation(self):
        with self.subTest(seller=Seller.__name__, pending_at_final=True):
            seller = self.make(Seller)
            for turn in range(1, 10):
                self.respond(seller, msg([line(price=200 + 70 * (turn - 1))], turn))
            action = self.respond(seller, {"type": "message", "round": 10,
                                           "text": "Actually remove A from the order."})
            self.assertEqual(action["type"], "walk_away")
            self.assertIsNone(seller.receipts[-1]["accepted_items"])
        with self.subTest(seller=Seller.__name__, partial_confirmation=True):
            seller = self.make(Seller)
            for turn in range(1, 8):
                self.respond(seller, msg([line(price=200 + 70 * (turn - 1))], turn))
            self.respond(seller, {"type": "message", "round": 8,
                                  "text": "Actually remove A from the order."})
            # An added unrequested line prevents a complete comparable
            # confirmation. Numeric evidence alone cannot clear ambiguity.
            self.respond(seller, msg([line(price=790), line("B", price=1)], 9))
            action = self.respond(seller, msg([line(price=850), line("B", price=1)], 10))
            self.assertEqual(action["type"], "walk_away")
            self.assertIsNone(seller.receipts[-1]["accepted_items"])

    def test_revised_scope_resets_totals_and_never_accepts_changed_basket_implicitly(self):
        seller = self.make(Seller)
        for turn in range(1, 5):
            self.respond(seller, msg([line(qty=2, price=100 + turn * 80), line("B", 2, 100)], turn))
        action = self.respond(seller, msg([line(qty=1, price=790)], 5, "Use this complete revised basket instead."))
        self.assertEqual(action["type"], "offer")
        self.assertEqual(seller.scope, {"A": 1})
        self.assertEqual(len(seller.bid_history), 1)
        self.assertEqual(seller.bid_history[0]["total"], Decimal(790))
        self.assertEqual(seller.bid_history[0]["turn"], 5)

    def test_private_metadata_and_negotiation_id_do_not_select_policy(self):
        ordinary, misleading = self.make(Seller), self.make(Seller)
        misleading.start("manipulator-neg-001-reservation-0.99")
        for turn, price in enumerate((300, 340, 410, 500, 620), 1):
            public = msg([line(price=price)], turn)
            poisoned = dict(public, buyer="cooperative", reservation=.9999, anchor=.99,
                            deadline=1, exponent=3, seed=999999)
            self.assertEqual(self.respond(ordinary, public), self.respond(misleading, poisoned))

    def test_short_horizons_and_restart_clear_evidence_and_terminal_state(self):
        for rounds in (1, 2):
            seller = self.make(Seller, rounds)
            first = self.respond(seller, msg([line(price=950)], text="This is my final offer."))
            self.assertEqual(first["type"], "accept")
            count = len(seller.receipts)
            self.assertEqual(seller.respond(msg([line(price=999)], 3))["type"], "walk_away")
            self.assertEqual(len(seller.receipts), count)
            seller.start("fresh-episode")
            self.assertEqual(seller.bid_history, [])
            self.assertEqual(seller.receipts, [])
            self.assertEqual(seller.turn, 0)
            self.assertFalse(seller.finished)
            self.assertEqual(self.respond(seller, msg([line(price=950)], text="My final offer."))["type"], "accept")

    def test_completed_episode_ignores_scope_messages_before_any_state_mutation(self):
        for incoming in ({"type": "message", "text": "Actually remove A from the order.", "round": 2},
                         {"type": "message", "text": "Actually remove A.", "items": "invalid", "round": 2},
                         msg([line(price=950)], 2)):
            with self.subTest(seller=Seller.__name__, incoming=incoming):
                seller = self.make(Seller)
                self.assertEqual(self.respond(seller, msg([line(price=950)], text="My final offer."))["type"], "accept")
                frozen = deepcopy(seller.__dict__)
                self.assertEqual(seller.respond(deepcopy(incoming))["type"], "walk_away")
                self.assertEqual(seller.__dict__, frozen,
                                 "Completed episodes cannot change pending scope or any other state")


class ForecastContracts(unittest.TestCase):
    def checked(self, observations, target, listed=1000, noise=10):
        result = forecast(observations, target, listed, noise)
        self.assertIsInstance(result["reason"], str)
        self.assertEqual(result["target_turn"], target)
        predictions = result["predictions"]
        if predictions:
            self.assertAlmostEqual(sum(p["weight"] for p in predictions), 1, places=6)
        for prediction in predictions:
            self.assertIsInstance(prediction["model"], str)
            for key in ("total", "weight", "uncertainty"):
                self.assertTrue(math.isfinite(prediction[key]))
            self.assertGreaterEqual(prediction["weight"], 0)
            self.assertGreaterEqual(prediction["uncertainty"], 0)
            self.assertGreaterEqual(prediction["total"], 0)
            self.assertLessEqual(prediction["total"], listed)
        return result

    def reserve_quote(self, values, weak=False, stale=False):
        seller = Seller(STORE, POLICY)
        seller.scope = seller.original_scope = {"A": 1}
        seller.prices, seller.turn = {"A": 1000}, 10
        stop = 9 if stale else 10
        seller.observations = points(values, stop - len(values) + 1)
        if weak:
            seller.observations[0]["weak"] = True
        seller.bid_history = seller.observations[-2:]
        belief = {"reason": "test_band", "latest_turn": stop, "latest_total": values[-1], "predictions": [
            {"model": "band", "total": 960, "uncertainty": 5, "weight": 1.0}]}
        return seller._choose_final(belief)

    def test_coarse_bid_spacing_keeps_cushion_despite_a_shared_price_offset(self):
        reserves = [self.reserve_quote(values)[1]["requested_reserve"]
                    for values in ([900, 920, 940], [899, 919, 939])]
        self.assertEqual(reserves, [5, 5])
        offer, details = self.reserve_quote([901, 910, 932])
        self.assertEqual(details["requested_reserve"], 1.25)
        self.assertGreaterEqual(offer[0]["unit_price"], 800)
        self.assertLessEqual(offer[0]["unit_price"], 1000)

    def test_unreliable_bid_history_keeps_the_full_forecast_cushion(self):
        for values, options in (([899, 919, 939], {"weak": True}),
                                ([919, 939], {}), ([899, 919, 939], {"stale": True}),
                                ([899.5, 919.5, 939.5], {}), ([900, 900, 900], {})):
            with self.subTest(values=values, options=options):
                self.assertEqual(self.reserve_quote(values, **options)[1]["requested_reserve"], 5)

    def test_no_history_and_sparse_history_have_explicit_fallback(self):
        self.assertEqual(self.checked([], 10)["predictions"], [])
        self.assertEqual(self.checked(points([500]), 2)["predictions"], [])
        two = self.checked(points([500, 600]), 3)
        self.assertTrue(two["predictions"], "The declared two-point linear fallback must remain explicit")

    def test_three_accelerating_histories_cover_previously_missed_floors(self):
        cases = (([2280, 2520, 2790], 3069, 6000),
                 ([3490, 3920, 4380], 4846, 8000),
                 ([670, 740, 820], 911, 1500))
        for values, floor, listed in cases:
            with self.subTest(floor=floor):
                self.assertLess(2 * values[-1] - values[-2], floor)
                result = self.checked(points(values, 8), 11, listed, 10)
                self.assertTrue(result["predictions"])
                self.assertTrue(any(p["weight"] > 0 and p["total"] + p["uncertainty"] >= floor
                                    for p in result["predictions"]))

    def test_flat_stall_and_reversal_do_not_become_certain_growth(self):
        for values in ([500, 500, 500, 500], [300, 450, 600, 600, 600], [300, 450, 650, 500]):
            with self.subTest(values=values):
                result = self.checked(points(values), len(values) + 1)
                supported = [p for p in result["predictions"] if p["weight"] > 0]
                if supported:
                    # A flat/reversing latest regime must remain in the uncertainty
                    # envelope, rather than every weighted model asserting growth.
                    self.assertTrue(any(p["total"] - p["uncertainty"] <= values[-1] for p in supported))

    def test_absolute_horizon_keeps_missing_response_time(self):
        history = points([200, 300, 400, 500], 5)
        one = self.checked(history, 9)
        two = self.checked(history, 10)
        self.assertEqual(one["latest_turn"], 8)
        self.assertEqual(two["latest_turn"], 8)
        self.assertEqual(two["latest_total"], 500)
        by_name = {p["model"]: p for p in two["predictions"]}
        for prediction in one["predictions"]:
            if prediction["model"] in by_name:
                self.assertGreaterEqual(by_name[prediction["model"]]["uncertainty"], prediction["uncertainty"])
