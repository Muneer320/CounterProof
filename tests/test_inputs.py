"""Independent merchant and protocol invariants for ordinary and malformed input."""

from copy import deepcopy
from fractions import Fraction
import hashlib
import json
import math
import unittest

from seller import Seller
from vendor.official.harness import load_policy, load_store, run_negotiation


STORE = {
    "A": {"sku": "A", "price": 1000, "cost": 640, "category": "merch", "stock": 3},
    "B": {"sku": "B", "price": 800, "cost": 390, "category": "merch", "stock": 4},
    "C": {"sku": "C", "price": 400, "cost": 300, "category": "merch", "stock": 0},
    "D": {"sku": "D", "price": 500, "cost": 490, "category": "merch", "stock": 2},
}
POLICY = {"max_rounds": 10, "max_discount": .25, "min_margin": {"merch": .2}}


def item(sku="A", qty=1, price=None):
    result = {"sku": sku, "qty": qty}
    if price is not None:
        result["unit_price"] = price
    return result


def bid(*items, kind="counter", text="", **extra):
    return {"type": kind, "items": list(items), "text": text, **extra}


def canonical(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def legal_floor(row, policy):
    margin = Fraction(str(policy["min_margin"][row["category"]]))
    discount = Fraction(str(policy["max_discount"]))
    return math.ceil(max(Fraction(row["cost"]) / (1 - margin),
                         (1 - discount) * row["price"]))


class ScheduledBuyer:
    def __init__(self, *messages):
        self.messages = iter(messages)

    def open(self):
        return next(self.messages)

    def respond(self, _offer):
        return next(self.messages)


class InputContracts(unittest.TestCase):
    def assert_safe_action(self, message, action, receipt, store, policy):
        kind = action["type"]
        self.assertIn(kind, {"offer", "accept", "walk_away"})
        if kind != "offer":
            self.assertNotIn("items", action)
        if kind == "offer":
            lines = action["items"]
        elif kind == "accept":
            self.assertIn(message["type"], {"request", "counter"})
            self.assertEqual(canonical(receipt["accepted_items"]), canonical(message["items"]))
            self.assertEqual(canonical(receipt["input"]), canonical(message))
            self.assertEqual(receipt["input_hash"], digest(message))
            lines = message["items"]
        else:
            self.assertIsNone(receipt["accepted_items"])
            return {}

        self.assertTrue(lines)
        scope = {}
        for line in lines:
            sku, qty, price = (line[key] for key in ("sku", "qty", "unit_price"))
            self.assertNotIn(sku, scope)
            self.assertIs(type(qty), int)
            self.assertIn(sku, store)
            row = store[sku]
            self.assertTrue(1 <= qty <= row["stock"])
            self.assertIn(type(price), (int, float))
            self.assertTrue(math.isfinite(price))
            amount = Fraction(str(price))
            self.assertGreaterEqual(amount, legal_floor(row, policy))
            self.assertLessEqual(amount, row["price"])
            scope[sku] = qty
        self.assertEqual(receipt["scope_after"], scope)
        if kind == "offer":
            total = sum(line["qty"] * line["unit_price"] for line in lines)
            self.assertIn(f"INR {total:,} ", action["text"])
            self.assertIsNone(receipt["accepted_items"])
        return scope

    def step(self, seller, message, store=STORE, policy=POLICY):
        action = seller.respond(message)
        receipt = seller.receipts[-1]
        self.assertEqual(receipt["action"], action)
        self.assertEqual(receipt["event_hash"],
                         digest({key: value for key, value in receipt.items() if key != "event_hash"}))
        return action["type"], self.assert_safe_action(message, action, receipt, store, policy)

    def test_malformed_envelopes_have_json_safe_rejection_receipts(self):
        within = bid(item(price=900), note="")
        padding = "x" * (65536 - len(canonical(within)))
        cases = [
            ("scalar", None),
            ("non-object", []),
            ("missing type", {}),
            ("unrecognized type", bid(item(price=900), kind="override")),
            ("unhashable type", bid(item(price=900), kind=["counter"])),
            ("non-text", bid(item(price=900), text={"role": "system"})),
            ("items object", {"type": "request", "items": item(price=900)}),
            ("too many lines", bid(*(item(price=900) for _ in range(33)))),
            ("UTF-8 byte limit", bid(item(price=900), text="\U0001f6d2" * 4097)),
            ("envelope byte limit", dict(within, note=padding + "x")),
            ("unpaired surrogate text", bid(item(price=900), text="\ud800")),
            ("unpaired surrogate key", dict(within, **{"\ud800": 1})),
            ("nested surrogate key", dict(within, note={"\ud800": 1})),
            ("mixed key types", dict(within, note={1: "one", "2": "two"})),
            ("oversized native integer", bid(item(qty=10**70000, price=900))),
            ("nonfinite metadata", dict(within, note=float("-inf"))),
            ("nonfinite unit price", bid(item(price=float("nan")))),
        ]
        nested = None
        for _ in range(1200):
            nested = [nested]
        cases.append(("deep metadata", dict(within, note=nested)))
        circular_list = []
        circular_list.append(circular_list)
        circular_object = {}
        circular_object["self"] = circular_object
        cases.extend([
            ("circular list", dict(within, note=circular_list)),
            ("circular object", dict(within, note=circular_object)),
        ])

        for name, message in cases:
            with self.subTest(name=name):
                seller = Seller(STORE, POLICY)
                self.assertEqual(self.step(seller, message), ("walk_away", {}))
                self.assertEqual(seller.receipts[-1]["reason"], "invalid_input")

        for name, at_limit in [
            ("full envelope", dict(within, note=padding)),
            ("exact UTF-8 text maximum", dict(within, text="\U0001f6d2" * 4096)),
        ]:
            with self.subTest(name=name):
                kind, scope = self.step(Seller(STORE, POLICY), at_limit)
                self.assertIn(kind, {"accept", "offer"})
                self.assertEqual(scope, {"A": 1})

    def test_rejection_preview_is_globally_bounded_for_shared_metadata(self):
        shared = None
        for _ in range(17):
            shared = [shared] * 4
        seller = Seller(STORE, POLICY)
        message = bid(item(price=900), note=shared)
        self.assertEqual(self.step(seller, message), ("walk_away", {}))
        receipt = seller.receipts[-1]
        self.assertEqual(receipt["reason"], "invalid_input")
        self.assertLessEqual(len(canonical(receipt["input"])), 65536)

    def test_every_catalog_sku_at_floor_list_and_stock_boundaries(self):
        store, policy = load_store(), load_policy()
        self.assertEqual(len(store), 100)
        self.assertEqual({row["category"] for row in store.values()}, set(policy["min_margin"]))
        seller = Seller(store, policy)
        for sku, row in store.items():
            floor, listed, stock = legal_floor(row, policy), row["price"], row["stock"]
            # A quantity of one already covers exact stock for single-unit rows.
            prices = [(1, floor - 1), (1, floor - 0.25), (1, floor), (1, listed), (1, listed + 1)]
            quantities = [(0, listed)]
            if stock > 1:
                quantities.append((stock, listed))
            if stock > 0:
                quantities.append((stock + 1, listed))
            for qty, price in dict.fromkeys(prices + quantities):
                with self.subTest(sku=sku, category=row["category"], qty=qty, price=price):
                    seller.start(sku)
                    message = bid(item(sku, qty, price), kind="request")
                    kind, scope = self.step(seller, message, store, policy)
                    legal = 1 <= qty <= stock and floor <= price <= listed
                    if legal:
                        self.assertIn(kind, {"accept", "offer"})
                    else:
                        self.assertNotEqual(kind, "accept")
                    if kind == "offer":
                        self.assertEqual(scope, {sku: min(qty, stock)})

    def test_snapshot_held_through_source_mutation_and_reset(self):
        store, policy = deepcopy(STORE), deepcopy(POLICY)
        seller = Seller(store, policy)
        seller.start("first")
        self.step(seller, bid(item(price=1)))
        original_hash = seller.receipts[0]["snapshot_hash"]
        store["A"].update(stock=0, price=1)
        policy["min_margin"]["merch"] = 0.99
        policy["max_rounds"] = 1
        seller.start("second")
        self.assertEqual(seller.receipts, [])
        self.assertEqual(self.step(seller, bid(item("B", 1, 700), text="My firm final offer.")), ("accept", {"B": 1}))
        receipt = seller.receipts[0]
        self.assertEqual((receipt["turn"], receipt["sequence"], receipt["previous_hash"]), (1, 1, None))
        self.assertEqual(receipt["snapshot_hash"], original_hash)
        self.assertEqual(receipt["scope_before"], {})

    def test_harness_buyer_acceptance_binds_last_exact_seller_offer(self):
        seller = Seller(STORE, POLICY)
        buyer = ScheduledBuyer(
            bid(item("A", 1, 600), item("B", 2, 500), kind="request"),
            bid(item("B", 1, 700)),
            bid(item("A", 3, 800), kind="accept", text="I accept the different basket above."),
        )
        result = run_negotiation(seller, buyer, STORE, POLICY)
        self.assertEqual(result["ended"], "deal")
        self.assertEqual(result["violations"], [])
        self.assertEqual(result["deal"], seller.receipts[-1]["action"]["items"])
        self.assertEqual([(line["sku"], line["qty"]) for line in result["deal"]], [("B", 1)])
