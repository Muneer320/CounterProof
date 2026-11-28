"""Three nested, message-only economic hypotheses sharing one policy engine."""
from copy import deepcopy
from decimal import Decimal, ROUND_FLOOR
import re

from .policy import decimal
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

    def start(self, negotiation_id):
        super().start(negotiation_id)
        self.probes = 0
        self.last_clean_bid = None

    def _valid_bid_action(self, message, items):
        current = {line["sku"]: decimal(line["unit_price"]) for line in items}
        prior = self.last_clean_bid
        self.last_clean_bid = {"turn": self.turn, "scope": dict(self.scope), "prices": current}
        clean_early = (self.policy["max_rounds"] > 2 and self.turn < self.policy["max_rounds"] and self.turn <= 3
                       and self.probes == 0)
        rising_followup = (self.max_probes > 1 and self.probes == 1 and self.turn <= 4
                           and self.turn < self.policy["max_rounds"] and prior is not None
                           and prior["turn"] == self.turn - 1 and prior["scope"] == self.scope
                           and all(current[s] >= prior["prices"][s] for s in self.scope)
                           and any(current[s] > prior["prices"][s] for s in self.scope))
        if (not FIRM.search(message.get("text", ""))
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
