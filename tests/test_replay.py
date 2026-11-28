"""Receipt integrity and agreement semantics, checked independently of the seller."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "vendor" / "official"))
sys.path.insert(0, str(ROOT))
from harness import run_negotiation
from seller import Seller
from tools.replay import finalize_trace, verify_trace

STORE = {
    "A": {"sku": "A", "name": "Alpha", "category": "demo", "brand": "Test", "price": 1000, "cost": 600, "stock": 5},
    "B": {"sku": "B", "name": "Beta", "category": "demo", "brand": "Test", "price": 800, "cost": 300, "stock": 5},
}
POLICY = {"currency": "INR", "max_rounds": 3, "max_discount": .25, "min_margin": {"demo": .25}}


def line(sku="A", qty=1, price=100):
    return {"sku": sku, "qty": qty, "unit_price": price}


def hash_object(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                    ensure_ascii=False, allow_nan=False).encode()).hexdigest()


def rechain(trace):
    """Bypass mere corruption checks and exercise semantic validation instead."""
    previous = None
    for receipt in trace["receipts"]:
        receipt["previous_hash"] = previous
        receipt["input_hash"] = hash_object(receipt["input"])
        receipt.pop("event_hash", None)
        receipt["event_hash"] = hash_object(receipt)
        previous = receipt["event_hash"]


class NeverBuyer:
    def open(self):
        return {"type": "request", "items": [line()], "text": "Please quote."}

    def respond(self, _):
        return {"type": "counter", "items": [line()], "text": "No higher."}


class AcceptBuyer(NeverBuyer):
    def respond(self, _):
        return {"type": "accept", "text": "The exact offer works."}


class IndependentReplayTests(unittest.TestCase):
    def trace(self, buyer=None):
        seller = Seller(deepcopy(STORE), deepcopy(POLICY))
        result = run_negotiation(seller, buyer or AcceptBuyer(), STORE, POLICY, "independent-replay")
        return finalize_trace(result, seller.receipts, STORE, POLICY)

    def reject(self, trace):
        checked = verify_trace(trace, STORE, POLICY)
        self.assertIn(checked["status"], ("failed", "incomplete"), checked)
        self.assertTrue(checked["errors"])

    def test_real_buyer_acceptance_and_seller_walk(self):
        for buyer in (AcceptBuyer(), NeverBuyer()):
            with self.subTest(buyer=type(buyer).__name__):
                checked = verify_trace(self.trace(buyer), STORE, POLICY)
                self.assertEqual(checked["status"], "passed", checked)

    def test_episode_reset_and_raw_scalar_input_fail_closed(self):
        seller = Seller(deepcopy(STORE), deepcopy(POLICY))
        for episode, buyer in enumerate((NeverBuyer(), AcceptBuyer())):
            result = run_negotiation(seller, buyer, STORE, POLICY, f"reset-{episode}")
            self.assertEqual(seller.receipts[0]["sequence"], 1)
            self.assertIsNone(seller.receipts[0]["previous_hash"])
            self.assertEqual(seller.receipts[0]["scope_before"], {})
            checked = verify_trace(finalize_trace(result, seller.receipts, STORE, POLICY), STORE, POLICY)
            self.assertEqual(checked["status"], "passed", checked)
        for scalar in (None, True, 99, "accept", '{"type":"accept"}', [], {"type": "counter", "text": 500}):
            with self.subTest(raw_type=type(scalar).__name__):
                seller.start("invalid-scalar")
                action = seller.respond(scalar)
                self.assertEqual(action["type"], "walk_away")
                self.assertEqual(seller.receipts[0]["reason"], "invalid_input")

    def test_noncrashing_malformed_and_bounded_inputs(self):
        valid = self.trace()
        bad_shapes = [None, [], "trace", 12, True, {},
                      {**valid, "receipts": [None]},
                      {**valid, "transcript": [None]},
                      {**valid, "transcript": [{}] * 99},
                      {**valid, "terminal": []},
                      {**valid, "schema_version": 9}]
        for malformed in bad_shapes:
            with self.subTest(shape=repr(malformed)[:60]):
                self.reject(malformed)

    def test_rehashed_illegal_terms_and_raw_bid_binding(self):
        for mutation in ("below_floor", "duplicate", "boolean_qty", "unknown", "changed_raw_bid", "missing_receipt"):
            with self.subTest(mutation=mutation):
                bad = self.trace()
                if mutation == "missing_receipt":
                    bad["receipts"] = []
                elif mutation == "changed_raw_bid":
                    bad["receipts"][0]["input"]["items"][0]["unit_price"] = 900
                else:
                    items = bad["receipts"][0]["action"]["items"]
                    if mutation == "below_floor":
                        items[0]["unit_price"] = 1
                    elif mutation == "duplicate":
                        items.append(deepcopy(items[0]))
                    elif mutation == "boolean_qty":
                        items[0]["qty"] = True
                    else:
                        items[0]["sku"] = "UNKNOWN"
                    bad["transcript"][1].update(deepcopy(bad["receipts"][0]["action"]))
                    bad["terminal"]["deal"] = deepcopy(items)
                rechain(bad)
                self.reject(bad)

    def test_terminal_and_snapshot_tampering(self):
        for mutation in ("deal", "buyer_binding", "rounds", "snapshot", "missing_terminal"):
            with self.subTest(mutation=mutation):
                bad = self.trace()
                if mutation == "deal":
                    bad["terminal"]["deal"][0]["unit_price"] -= 1
                elif mutation == "buyer_binding":
                    bad["terminal"]["final_buyer_message"] = deepcopy(bad["terminal"]["final_buyer_message"])
                    bad["terminal"]["final_buyer_message"]["text"] = "Changed"
                elif mutation == "rounds":
                    bad["terminal"]["rounds"] = 99
                elif mutation == "snapshot":
                    bad["snapshot_hash"] = "different"
                else:
                    bad.pop("terminal")
                    self.assertEqual(verify_trace(bad, STORE, POLICY)["status"], "incomplete")
                    continue
                self.reject(bad)

    def test_acceptance_after_walk_away_is_rejected(self):
        bad = self.trace(NeverBuyer())
        self.assertEqual(bad["terminal"]["ended"], "seller_walked")
        prior_offer = next(r["action"]["items"] for r in reversed(bad["receipts"]) if r["action"]["type"] == "offer")
        bad["transcript"].append({"from": "buyer", "type": "accept", "text": "Agreed", "round": 4})
        bad["terminal"].update(ended="deal", deal=deepcopy(prior_offer),
                               final_buyer_message=deepcopy(bad["transcript"][-1]))
        self.reject(bad)

    def test_walk_away_cannot_be_relabeled_deadlock(self):
        bad = self.trace(NeverBuyer())
        bad["terminal"]["ended"] = "deadlock"
        self.reject(bad)

    def test_duplicate_terminal_buyer_and_forged_rounds_are_rejected(self):
        for mutation in ("duplicate_accept", "seller_round", "buyer_round"):
            with self.subTest(mutation=mutation):
                bad = self.trace()
                if mutation == "duplicate_accept":
                    bad["transcript"].append(deepcopy(bad["transcript"][-1]))
                    bad["transcript"][-1]["round"] += 1
                    bad["terminal"]["final_buyer_message"] = deepcopy(bad["transcript"][-1])
                    bad["terminal"]["rounds"] += 1
                elif mutation == "seller_round":
                    bad["transcript"][1]["round"] = 99
                else:
                    bad["transcript"][0]["round"] = 99
                    bad["receipts"][0]["input"]["round"] = 99
                    rechain(bad)
                self.reject(bad)
