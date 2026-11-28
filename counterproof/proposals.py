"""Small observable-message profit and rejection-risk hypotheses.

All variants reuse the shared merchant policy and exact-bid acceptance.
The strict variants reserve the last seller turn for accept or walk.
The conservative Curve variants can quote on turn ten: their forecast and
rounding cushion reduces empirical rejection risk, not a zero-deadlock guarantee.
No buyer identity, private budget, scenario or future message is available.
"""
from copy import deepcopy
from decimal import Decimal
import math

from .frontier import CurveSeller, DeadlineCurveSeller
from .policy import decimal
from .opponent import support
from .seller import offer_text


class LargerProbeMixin:
    """Scale an already-authorized bounded uplift, capped at the prior ask."""
    probe_multiplier = 2

    def _valid_bid_action(self, message, items):
        previous_ask = dict(self.prices)
        action, reason = super()._valid_bid_action(message, items)
        if reason != "bounded_profit_probe":
            return action, reason
        current = {line["sku"]: decimal(line["unit_price"]) for line in items}
        increased = False
        for line in action["items"]:
            before = line["unit_price"]
            sku = line["sku"]
            line["unit_price"] = min(previous_ask[sku], math.floor(
                current[sku] + self.probe_multiplier * (line["unit_price"] - current[sku])))
            increased = increased or line["unit_price"] > before
        self.prices = {line["sku"]: line["unit_price"] for line in action["items"]}
        self.last_offer = deepcopy(action["items"])
        action["text"] = offer_text(action["items"])
        return action, "larger_bounded_profit_probe" if increased else reason


class StrictLargerProbeSeller(LargerProbeMixin, DeadlineCurveSeller):
    """Larger bounded probes with the strict final accept-or-walk control."""


# Preserve the earlier development runner's name without duplicate logic.
LargerProbeSeller = StrictLargerProbeSeller


class PatientConcessionSeller(DeadlineCurveSeller):
    """Rejected development alternative: slower ordinary concessions."""

    def _next_prices(self):
        return {sku: max(self.floors[sku], (7 * price + self.floors[sku] + 7) // 8)
                for sku, price in self.prices.items()}


class ConservativeCurveSeller(CurveSeller):
    """Shade F2's chosen quote for forecast and price-rounding uncertainty.

The reserve depends on the public basket size and list total, not a buyer's
identity or hidden cap. A final counter may still be rejected and deadlock.
"""

    def _choose_final(self, belief):
        offer, choice = super()._choose_final(belief)
        if offer is None:
            return offer, choice
        minimum, maximum, cost, potential = self._totals()
        old_price = sum(line["qty"] * line["unit_price"] for line in offer)
        reserve = max(Decimal(2) * sum(self.scope.values()),
                      Decimal("0.005") * decimal(maximum))
        budget = max(decimal(minimum), decimal(old_price) - reserve)
        shaded = self._allocate_budget(self.scope, budget)
        if shaded is None:
            raise AssertionError("Conservative quote allocation failed")
        new_price = sum(line["qty"] * line["unit_price"] for line in shaded)
        q = support(belief, new_price, stale=choice["stale_turns"] > 0,
                    weak=self.observations[-1].get("weak", False))
        expected = q * (new_price - cost) / potential - (1 - q) * .25
        if expected <= 0:
            return None, None
        details = dict(choice, unshaded_price=old_price,
                       unshaded_modeled_support=choice["modeled_support"],
                       unshaded_expected_score=choice["expected_score"],
                       modeled_support=q, expected_score=expected,
                       requested_reserve=float(reserve),
                       actual_price_reduction=old_price - new_price,
                       price=new_price,
                       reserve_reason="basket_size_and_list_total_forecast_cushion",
                       terminal_guarantee=False)
        return shaded, details


class ConservativeProbeSeller(LargerProbeMixin, ConservativeCurveSeller):
    """Combine bounded larger probes with empirical final-quote cushioning."""
