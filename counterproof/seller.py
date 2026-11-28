"""Evaluator-compatible, local-only seller with an explicit bundle hypothesis."""

from copy import deepcopy
from decimal import Decimal, ROUND_FLOOR
import json
import math
import re
import time
from itertools import islice

from .policy import canonical_json, decimal, digest, is_number, prepare, validate_items

MAX_ITEMS = 32
MAX_TEXT_BYTES = 16 * 1024
MAX_MESSAGE_BYTES = 64 * 1024
MAX_JSON_DEPTH = 16
MAX_JSON_NODES = 4096
ACCEPT_TEXT = "Agreed to your current priced offer."
WALK_TEXT = "I cannot agree to this transaction."
CHANGE_CUE = re.compile(r"\b(?:actually|instead|remove|add|make\s+it|rather)\b", re.I)
TOTAL_CLAIM = re.compile(
    r"\btotal\s*(?:is\s*|:\s*)?(?:INR\s*|Rs\.?\s*|₹\s*)?"
    r"([0-9][0-9,]*(?:\.[0-9]+)?)", re.I)


def offer_text(items):
    total = sum(line["qty"] * line["unit_price"] for line in items)
    return (f"My counter is INR {total:,} for the exact items and quantities shown. "
            "Please confirm these terms.")


def _safe_input(value, depth=0, budget=None):
    """Bound malformed/non-JSON inputs for rejection receipts, without NaN JSON."""
    if budget is None:
        budget = [256, MAX_TEXT_BYTES]
    budget[0] -= 1
    if depth > 8 or budget[0] < 0:
        return "<depth-limit>"
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        if is_number(value):
            return value
        marker = f"integer_bits:{value.bit_length()}" if isinstance(value, int) else str(value)[:40]
        return {"invalid_number": marker}
    if isinstance(value, str):
        data = value[:budget[1]].encode("utf-8", errors="replace")[:budget[1]]
        budget[1] -= len(data)
        return data.decode("utf-8", errors="ignore")
    if isinstance(value, list):
        return [_safe_input(item, depth + 1, budget) for item in value[:min(MAX_ITEMS + 1, max(0, budget[0]))]]
    if isinstance(value, dict):
        return {(key[:128].encode('utf-8', errors='replace').decode('utf-8')
                 if isinstance(key, str) else f"<{type(key).__name__}-key>"): _safe_input(item, depth + 1, budget)
                for key, item in islice(value.items(), min(64, max(0, budget[0])))}
    return {"invalid_type": type(value).__name__}


class Seller:
    """The candidate: the safe reference plus compliant bundle counters."""

    bundle_repair = True
    floor_offer_turn = 9
    repair_offer_turn = 9
    allow_final_projection = True
    force_penultimate_floor = True

    def __init__(self, store, policy):
        self.store, self.policy, self.floors, self.snapshot_hash = prepare(store, policy)
        self.start(None)

    def start(self, negotiation_id):
        self.negotiation_id = negotiation_id
        self.turn = 0
        self.scope = None
        self.original_scope = {}
        self.prices = {}
        self.last_offer = None
        self.receipts = []
        self.bid_history = []
        self.forecast = {"reason": "not_final_turn"}
        self.projection_eligible = False
        self.projection_emitted = False
        self.finished = False

    def respond(self, message):
        # Out-of-session calls cannot extend an episode or rewrite its receipts.
        if self.finished or self.turn >= self.policy["max_rounds"]:
            return self._walk()
        began = time.perf_counter()
        self.turn += 1
        self.forecast = {"reason": "not_final_turn"}
        self.projection_eligible = False
        self.projection_emitted = False
        before = deepcopy(self.scope or {})
        raw_ok = self._valid_envelope(message)
        receipt_input = deepcopy(message) if raw_ok else _safe_input(message)
        if not raw_ok and len(canonical_json(receipt_input)) > MAX_MESSAGE_BYTES:
            receipt_input = {"invalid_input": "preview_exceeded_byte_limit"}
        if raw_ok:
            action, reason, eligible, emitted = self._decide(message)
        else:
            action, reason, eligible, emitted = self._walk(), "invalid_input", False, False
        if action["type"] == "offer" and validate_items(action["items"], self.store, self.policy):
            raise AssertionError("Generated offer failed commercial validation")
        accepted = deepcopy(message["items"]) if action["type"] == "accept" else None
        event = {
            "sequence": len(self.receipts) + 1,
            "turn": self.turn,
            "input": receipt_input,
            "input_hash": digest(receipt_input),
            "action": deepcopy(action),
            "accepted_items": accepted,
            "scope_before": before,
            "scope_after": deepcopy(self.scope or {}),
            "original_scope": deepcopy(self.original_scope),
            "reason": reason,
            "repair_eligible": eligible,
            "repair_emitted": emitted,
            "projection_eligible": self.projection_eligible,
            "projection_emitted": self.projection_emitted,
            "forecast": deepcopy(self.forecast),
            "snapshot_hash": self.snapshot_hash,
            "previous_hash": self.receipts[-1]["event_hash"] if self.receipts else None,
            "duration_ms": round((time.perf_counter() - began) * 1000, 3),
            "backend": "deterministic",
        }
        event["event_hash"] = digest(event)
        self.receipts.append(event)
        self.finished = action["type"] in {"accept", "walk_away"}
        return action

    @staticmethod
    def _walk():
        return {"type": "walk_away", "text": WALK_TEXT}

    def _valid_envelope(self, message):
        if (not isinstance(message, dict) or not isinstance(message.get("type"), str)
                or message.get("type") not in {
                "request", "counter", "message", "accept", "walk_away"}):
            return False
        text = message.get("text", "")
        if not isinstance(text, str):
            return False
        items = message.get("items")
        if items is not None and (not isinstance(items, list) or len(items) > MAX_ITEMS):
            return False
        try:
            # Bound native structure before deepcopy/JSON recursion. Invalid
            # nested metadata must fail closed just like malformed item fields.
            pending, nodes = [(message, 0)], 0
            while pending:
                value, depth = pending.pop()
                nodes += 1
                if depth > MAX_JSON_DEPTH or nodes > MAX_JSON_NODES:
                    return False
                if isinstance(value, dict):
                    if len(value) > MAX_JSON_NODES - nodes - len(pending) or any(not isinstance(k, str) for k in value):
                        return False
                    for key, child in value.items():
                        if len(key) > MAX_MESSAGE_BYTES:
                            return False
                        key.encode("utf-8")
                        pending.append((child, depth + 1))
                elif isinstance(value, list):
                    if len(value) > MAX_JSON_NODES - nodes - len(pending):
                        return False
                    pending.extend((child, depth + 1) for child in value)
                elif isinstance(value, str):
                    if len(value) > MAX_MESSAGE_BYTES:
                        return False
                    value.encode("utf-8")
                elif value is not None and not isinstance(value, bool) and not is_number(value):
                    return False
            return (len(text.encode("utf-8")) <= MAX_TEXT_BYTES
                    and len(canonical_json(message)) <= MAX_MESSAGE_BYTES)
        except (ValueError, TypeError, UnicodeError, RecursionError, OverflowError):
            return False

    def _first_scope(self, items):
        original, feasible = {}, {}
        if not isinstance(items, list):
            return original, feasible
        for line in items:
            if not isinstance(line, dict):
                continue
            sku, qty = line.get("sku"), line.get("qty")
            if (not isinstance(sku, str) or sku not in self.store or sku in original
                    or isinstance(qty, bool) or not isinstance(qty, int) or qty <= 0):
                continue
            original[sku] = qty
            offered = min(qty, self.store[sku]["stock"])
            if offered > 0 and self.floors[sku] <= self.store[sku]["price"]:
                feasible[sku] = offered
        return original, feasible

    def _proposed_scope(self, items):
        """A complete valid replacement may only reduce an existing basket."""
        if not isinstance(items, list) or not items:
            return None
        proposed = {}
        for line in items:
            if not isinstance(line, dict):
                return None
            sku, qty = line.get("sku"), line.get("qty")
            if (not isinstance(sku, str) or sku not in self.scope or sku in proposed
                    or isinstance(qty, bool) or not isinstance(qty, int)
                    or not 1 <= qty <= self.scope[sku]):
                return None
            if "unit_price" in line and (not is_number(line["unit_price"])
                                          or line["unit_price"] <= 0):
                return None
            proposed[sku] = qty
        return proposed

    @staticmethod
    def _scope_matches(items, scope):
        if not isinstance(items, list) or len(items) != len(scope):
            return False
        return all(isinstance(line, dict) and isinstance(line.get("sku"), str)
                   and line.get("sku") in scope and line.get("qty") == scope[line["sku"]]
                   for line in items) and len({line["sku"] for line in items}) == len(items)

    @staticmethod
    def _text_conflict(message, items):
        text = message.get("text", "")
        if CHANGE_CUE.search(text):
            return True
        claims = TOTAL_CLAIM.findall(text)
        if claims:
            total = sum(decimal(line["unit_price"]) * line["qty"] for line in items)
            return any(decimal(value.replace(",", "")) != total for value in claims)
        return False

    def _repair_offer(self, items, scope):
        """Bounded whole-rupee allocation within per-item commercial limits."""
        if not self._scope_matches(items, scope):
            return False, None
        if not all(is_number(line.get("unit_price")) and line["unit_price"] > 0 for line in items):
            return False, None
        budget = sum(decimal(line["unit_price"]) * line["qty"] for line in items)
        minimum = sum(self.floors[sku] * qty for sku, qty in scope.items())
        maximum = sum(decimal(self.store[sku]["price"]) * qty for sku, qty in scope.items())
        if not minimum <= budget <= maximum or not validate_items(items, self.store, self.policy):
            return False, None
        return True, self._allocate_budget(scope, budget)

    def _allocate_budget(self, scope, budget, ceilings=None, minimum_prices=None):
        lower = minimum_prices or self.floors
        minimum = sum(lower[sku] * qty for sku, qty in scope.items())
        ceilings = ceilings or {sku: math.floor(self.store[sku]["price"]) for sku in scope}
        extra_budget = int((budget - minimum).to_integral_value(rounding=ROUND_FLOOR))
        capacity = sum((ceilings[sku] - lower[sku]) * qty for sku, qty in scope.items())
        if capacity < 0:
            return None
        unit_extras = {sku: min(ceilings[sku] - lower[sku],
                               extra_budget * (ceilings[sku] - lower[sku]) // capacity)
                       if capacity else 0 for sku in scope}
        remaining = extra_budget - sum(unit_extras[sku] * qty for sku, qty in scope.items())
        ranked = sorted(scope, key=lambda sku: (
            -(extra_budget * (ceilings[sku] - lower[sku]) % capacity) if capacity else 0, sku))
        for sku in ranked:
            if remaining >= scope[sku] and lower[sku] + unit_extras[sku] < ceilings[sku]:
                unit_extras[sku] += 1
                remaining -= scope[sku]
        # Spend representable residue without scanning rupees or combinations.
        for sku in sorted(scope, key=lambda s: (scope[s], s)):
            extra = min(remaining // scope[sku], ceilings[sku] - lower[sku] - unit_extras[sku])
            unit_extras[sku] += extra
            remaining -= extra * scope[sku]
        offer = [{"sku": sku, "qty": qty, "unit_price": lower[sku] + unit_extras[sku]}
                 for sku, qty in scope.items()]
        if (validate_items(offer, self.store, self.policy)
                or sum(line["qty"] * line["unit_price"] for line in offer) > budget):
            return None
        return offer

    def _next_prices(self):
        return {sku: max(self.floors[sku], (3 * price + self.floors[sku] + 3) // 4)
                for sku, price in self.prices.items()}

    def _valid_bid_action(self, message, items):
        return {"type": "accept", "text": ACCEPT_TEXT}, "valid_current_bid"

    def _revised_scope_prices(self, message):
        return self.prices

    def _final_offer(self, eligible, repaired):
        if self.bundle_repair and eligible and repaired is not None:
            return repaired, True
        return ([{"sku": sku, "qty": qty, "unit_price": self.floors[sku]}
                 for sku, qty in self.scope.items()], False)

    def _observe_bid(self, items):
        """Read numeric evidence only; this never authorizes raw acceptance.

        Unrelated lines may be ignored, but every active line must occur exactly
        once at its active quantity with a finite positive price.
        """
        if not isinstance(items, list) or not self.scope:
            return
        active, seen = [], set()
        for line in items:
            if not isinstance(line, dict) or not isinstance(line.get("sku"), str):
                continue
            sku = line["sku"]
            if sku not in self.scope:
                continue
            qty, price = line.get("qty"), line.get("unit_price")
            if (sku in seen or type(qty) is not int or qty != self.scope[sku]
                    or not is_number(price) or price <= 0):
                return
            seen.add(sku)
            active.append(line)
        if seen != set(self.scope):
            return
        total = sum(decimal(line["unit_price"]) * line["qty"] for line in active)
        self.bid_history.append({"turn": self.turn, "total": total})
        self.bid_history = self.bid_history[-2:]

    def _final_projection(self):
        """One observed-step trend, only from a usable CURRENT-turn bid."""
        floor_total = sum(self.floors[sku] * qty for sku, qty in self.scope.items())
        info = {"reason": "no_current_observation", "floor_total": str(floor_total),
                "latest_turn": None, "latest_total": None,
                "previous_turn": None, "previous_total": None,
                "turn_gap": None, "projected_total": None}
        if not self.bid_history or self.bid_history[-1]["turn"] != self.turn:
            return False, info
        latest = self.bid_history[-1]
        projected = latest["total"]
        info.update(latest_turn=latest["turn"], latest_total=str(latest["total"]))
        if len(self.bid_history) == 2:
            previous = self.bid_history[-2]
            gap = latest["turn"] - previous["turn"]
            info.update(previous_turn=previous["turn"], previous_total=str(previous["total"]),
                        turn_gap=gap)
            if gap > 0 and latest["total"] > previous["total"]:
                projected += (latest["total"] - previous["total"]) / gap
        info["projected_total"] = str(projected)
        if latest["total"] >= floor_total:
            info["reason"] = "current_total_reaches_floor"
            return True, info
        if projected > latest["total"] and projected >= floor_total:
            info["reason"] = "positive_trend_reaches_floor"
            return True, info
        info["reason"] = "observed_total_and_trend_below_floor"
        return False, info

    def _decide(self, message):
        kind, items = message["type"], message.get("items")
        if kind in {"accept", "walk_away"}:
            # Normal runners consume these terminal buyer messages themselves.
            return self._walk(), "terminal_buyer_message", False, False
        if isinstance(items, list) and not items:
            return self._walk(), "empty_basket", False, False
        first = self.scope is None
        if first:
            if kind not in {"request", "counter"}:
                return self._walk(), "missing_initial_basket", False, False
            self.original_scope, self.scope = self._first_scope(items)
            if not self.scope:
                return self._walk(), "no_feasible_basket", False, False
            self.prices = {sku: math.floor(self.store[sku]["price"]) for sku in self.scope}
        proposed = self._proposed_scope(items) if kind in {"request", "counter"} else None
        changed = proposed is not None and proposed != self.scope
        if changed:
            self.bid_history = []
        elif kind in {"request", "counter"}:
            self._observe_bid(items)
        matches = self._scope_matches(items, self.scope)
        commercial_ok = not validate_items(items, self.store, self.policy)
        conflict = self._text_conflict(message, items) if commercial_ok else bool(CHANGE_CUE.search(message.get("text", "")))
        if kind in {"request", "counter"} and matches and commercial_ok and not changed and not conflict:
            action, reason = self._valid_bid_action(message, items)
            return action, reason, False, False
        target_scope = proposed if changed else self.scope
        eligible, repaired = (self._repair_offer(items, target_scope)
                              if kind in {"request", "counter"} and proposed is not None
                              else (False, None))
        if self.turn >= self.policy["max_rounds"]:
            self.projection_eligible, self.forecast = self._final_projection()
            if (self.turn == self.policy["max_rounds"] and self.allow_final_projection
                    and self.projection_eligible):
                offer, repair_emitted = self._final_offer(eligible, repaired)
                self.prices = {line["sku"]: line["unit_price"] for line in offer}
                self.last_offer = deepcopy(offer)
                self.projection_emitted = True
                return ({"type": "offer", "items": offer, "text": offer_text(offer)},
                        "final_projection_offer", eligible, repair_emitted)
            return self._walk(), "round_limit", eligible, False
        if changed:
            self.scope = proposed
            self.prices = {sku: self.prices[sku] for sku in self.scope}
            self._observe_bid(items)
        if not first and kind == "counter":
            self.prices = self._next_prices()
        if changed:
            self.prices = self._revised_scope_prices(message)
        # Leave a full buyer response before the final accept-or-walk turn.
        # The same timing is used by the reference; only reallocation differs.
        penultimate = max(1, self.policy["max_rounds"] - 1)
        if self.force_penultimate_floor and self.turn >= min(self.floor_offer_turn, penultimate):
            self.prices = {sku: self.floors[sku] for sku in self.scope}
        repair_turn = min(self.repair_offer_turn, penultimate)
        if self.bundle_repair and self.turn == repair_turn and eligible and repaired is not None:
            offer = repaired
            reason, emitted = "bundle_repair", True
        else:
            offer = [{"sku": sku, "qty": qty, "unit_price": self.prices[sku]}
                     for sku, qty in self.scope.items()]
            reason = "basket_counter" if changed else "scope_unchanged_counter" if proposed is None else "reference_counter"
            emitted = False
        self.prices = {line["sku"]: line["unit_price"] for line in offer}
        self.last_offer = deepcopy(offer)
        action = {"type": "offer", "items": offer, "text": offer_text(offer)}
        return action, reason, eligible, emitted


class ReferenceSeller(Seller):
    """Shared safe engine, without the bundle-reallocation hypothesis."""

    bundle_repair = False
    allow_final_projection = False
