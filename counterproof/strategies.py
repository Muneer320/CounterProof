"""Three nested, message-only economic hypotheses sharing one policy engine."""
from copy import deepcopy
from decimal import Decimal, ROUND_FLOOR
import re
import math

from .policy import decimal, is_number, validate_items
from .seller import Seller, ACCEPT_TEXT, offer_text


FIRM = re.compile(r"\b(?:final|firm|last\s+offer|take\s+it\s+or\s+leave\s+it|not\s+a\s+rupee\s+more|cannot\s+increase|can't\s+increase)\b", re.I)


class MarginSeller(Seller):
    """Retain ordinary spread; only concede half of projected final surplus."""
    force_penultimate_floor = False
    repair_offer_turn = 0

    def _final_offer(self, eligible, repaired):
        floors = sum(self.floors[s] * q for s, q in self.scope.items())
        ceilings = self._next_prices()
        ordinary = sum(ceilings[s] * q for s, q in self.scope.items())
        projected = decimal(self.forecast["projected_total"])
        budget = min(decimal(ordinary), decimal(floors) + max(Decimal(0), projected - floors) / 2)
        offer = self._allocate_budget(self.scope, budget, ceilings)
        if offer is None:
            raise AssertionError("Final budget allocation is infeasible")
        return offer, False


class ProbeSeller(MarginSeller):
    """At most one small early probe; then bind the next clean legal bid."""
    max_probes = 1

    def _probe_deadline(self, followup):
        return 4 if followup else 3

    def _is_firm(self, text):
        return bool(FIRM.search(text))

    def start(self, negotiation_id):
        super().start(negotiation_id)
        self.probes = 0
        self.last_clean_bid = None

    def _valid_bid_action(self, message, items):
        current = {line["sku"]: decimal(line["unit_price"]) for line in items}
        prior = self.last_clean_bid
        self.last_clean_bid = {"turn": self.turn, "scope": dict(self.scope), "prices": current}
        clean_early = (self.policy["max_rounds"] > 2 and self.turn < self.policy["max_rounds"] and self.turn <= self._probe_deadline(False)
                       and self.probes == 0)
        rising_followup = (self.max_probes > 1 and self.probes == 1 and self.turn <= self._probe_deadline(True)
                           and self.turn < self.policy["max_rounds"] and prior is not None
                           and prior["turn"] == self.turn - 1 and prior["scope"] == self.scope
                           and all(current[s] >= prior["prices"][s] for s in self.scope)
                           and any(current[s] > prior["prices"][s] for s in self.scope))
        if (not self._is_firm(message.get("text", ""))
                and (clean_early or rising_followup)
                and all(current[s] < self.prices[s] for s in self.scope)):
            gap_share = Decimal("0.25") if self.probes == 0 else Decimal("0.125")
            list_share = Decimal("0.02") if self.probes == 0 else Decimal("0.01")
            prices = {s: int((current[s] + min(gap_share * (self.prices[s] - current[s]),
                                               list_share * decimal(self.store[s]["price"])))
                             .to_integral_value(rounding=ROUND_FLOOR)) for s in self.scope}
            # No token probe that accidentally undercuts an offered fraction.
            if all(prices[s] >= current[s] for s in self.scope) and any(prices[s] > current[s] for s in self.scope):
                self.probes += 1
                self.prices = prices
                offer = [{"sku": s, "qty": q, "unit_price": prices[s]} for s, q in self.scope.items()]
                self.last_offer = deepcopy(offer)
                return {"type": "offer", "items": offer, "text": offer_text(offer)}, "bounded_profit_probe"
        return {"type": "accept", "text": ACCEPT_TEXT}, "valid_current_bid"


class FollowupSeller(ProbeSeller):
    """A second smaller probe requires consecutive linewise bid improvement."""
    max_probes = 2


class EvidenceSeller(FollowupSeller):
    """Post-development correction: explicit urgency and late price evidence."""

    def _probe_deadline(self, followup):
        return self.policy["max_rounds"] - 1

    def _is_firm(self, text):
        # Negated finality is not an instruction to stop bargaining. This is a
        # small behavior signal, not arbitrary natural-language comprehension.
        cleaned = re.sub(r"\b(?:not|isn't|is\s+not)\s+(?:my\s+|a\s+)?(?:final|firm)\b", "", text, flags=re.I)
        cleaned = re.sub(r"\b(?:no|don't\s+need\s+an?|do\s+not\s+need\s+an?)\s+immediate\s+decision(?:\s+required)?\b", "", cleaned, flags=re.I)
        cleaned = re.sub(r"\b(?:not|isn't|am\s+not)\s+ready\s+to\s+(?:buy|order|pay|purchase)(?:\s+(?:now|today|immediately))?\b", "", cleaned, flags=re.I)
        deferred_purchase = bool(re.search(
            r"\b(?:(?:not|isn't|am\s+not)\s+ready\s+to\s+(?:buy|order|pay|purchase)|"
            r"not\s+(?:buying|ordering|paying|purchasing)|"
            r"ready\s+to\s+(?:buy|order|pay|purchase)\s+(?:next\s+\w+|tomorrow|later))\b", text, re.I))
        immediate_purchase = not deferred_purchase and bool(re.search(
            r"\b(?:buy|purchase|order|pay|collect|pick\s+up)\b[^\n.!?;]{0,24}\b(?:now|today|immediately|right\s+away)\b", cleaned, re.I))
        return (super()._is_firm(cleaned) or bool(re.search(
            r"\b(?:immediate\s+decision|(?:only\s+)?one\s+(?:response|chance)|decide\s+now|"
            r"cannot\s+wait|can't\s+wait|no\s+(?:more|further)\s+(?:rounds|negotiation))\b", cleaned, re.I)) or immediate_purchase)

    def _revised_scope_prices(self, message):
        items = message.get("items")
        if (self._scope_matches(items, self.scope)
                and not validate_items(items, self.store, self.policy)):
            # An explicit replacement offer is necessary for a changed scope,
            # but ordinary concessions must not undercut its executable bid.
            return {i["sku"]: max(self.prices[i["sku"]],
                    min(self.store[i["sku"]]["price"], math.ceil(i["unit_price"]))) for i in items}
        return self.prices

    def respond(self, message):
        self.quantity_signal = False
        return super().respond(message)

    def _observe_bid(self, items):
        if not isinstance(items, list) or not self.scope:
            return
        normalized, seen, changed = [], set(), False
        for item in items:
            if not isinstance(item, dict) or not isinstance(item.get("sku"), str) or item["sku"] not in self.scope:
                continue
            sku, qty, price = item["sku"], item.get("qty"), item.get("unit_price")
            if (sku in seen or type(qty) is not int or qty <= 0 or not is_number(price)
                    or not 0 < price <= self.store[sku]["price"]):
                return
            if qty != self.scope[sku]:
                # An ordinary feasible quantity revision may have conditional
                # bulk prices. Only objectively impossible expansion is weak
                # evidence for a new explicit offer at the existing quantity.
                if qty <= self.store[sku]["stock"] and qty <= self.original_scope[sku]:
                    return
                changed = True
            seen.add(sku)
            normalized.append({"sku": sku, "qty": self.scope[sku], "unit_price": price})
        if seen == set(self.scope):
            self.quantity_signal = changed
            super()._observe_bid(normalized)

    def _final_projection(self):
        eligible, info = super()._final_projection()
        info["weak_quantity_signal"] = getattr(self, "quantity_signal", False)
        return eligible, info
