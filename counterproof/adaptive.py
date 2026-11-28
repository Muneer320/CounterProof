"""Conservative negotiation with an explicit repeated-budget bundle quote.

The implementation reuses CounterProof's existing scope and budget allocator.
"""
from copy import deepcopy

from .proposals import ConservativeProbeSeller
from .policy import decimal
from .seller import offer_text


class AdaptiveSeller(ConservativeProbeSeller):
    """Match a repeated feasible total only through a fresh legal offer."""

    def start(self, negotiation_id):
        super().start(negotiation_id)
        self.plateau_previous = None

    def _decide(self, message):
        previous = self.plateau_previous
        self.plateau_previous = None
        action, reason, eligible, repaired = super()._decide(message)
        if (self.turn >= self.policy["max_rounds"] or action["type"] != "offer"
                or reason not in {"reference_counter", "scope_unchanged_counter"}
                or self.pending_scope_change or not eligible
                or message.get("type") not in {"request", "counter"}
                or not self._scope_matches(message.get("items"), self.scope)
                or self._text_conflict(message, message["items"])):
            return action, reason, eligible, repaired
        current = {"turn": self.turn, "scope": dict(self.scope),
                   "total": sum(line["qty"] * decimal(line["unit_price"]) for line in message["items"])}
        self.plateau_previous = current
        if (previous is None or previous["turn"] != self.turn - 1
                or previous["scope"] != current["scope"]
                or abs(current["total"] - previous["total"]) > sum(self.scope.values())):
            return action, reason, eligible, repaired
        usable, offer = self._repair_offer(message["items"], self.scope)
        if not usable or offer is None:
            return action, reason, eligible, repaired
        total = sum(line["qty"] * line["unit_price"] for line in offer)
        old_total = sum(line["qty"] * line["unit_price"] for line in action["items"])
        if total >= old_total:
            return action, reason, eligible, repaired
        self.prices = {line["sku"]: line["unit_price"] for line in offer}
        self.last_offer = deepcopy(offer)
        self.forecast = {"reason": "repeated_total_bundle_quote", "observed_total": str(current["total"]),
                         "quoted_total": total, "quote_turn": self.turn}
        return ({"type": "offer", "items": offer, "text": offer_text(offer)},
                "repeated_total_bundle_quote", True, True)
