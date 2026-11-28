"""Research-informed candidates: terminal pricing, curve beliefs, AC-next.

See docs/12 and research/BIBLIOGRAPHY.md. Original standard-library code;
not a reproduction of a paper's implementation or its claimed performance.
"""
from copy import deepcopy
from decimal import Decimal
import math
import re

from .opponent import forecast, support
from .policy import decimal
from .seller import ACCEPT_TEXT, CHANGE_CUE, offer_text
from .strategies import EvidenceSeller

CONDITIONS = re.compile(r"\b(?:subject\s+to|provided(?:\s+that)?|on\s+condition|only\s+if|"
                        r"if\s+you\s+(?:include|provide|cover|throw)|free\s+(?:shipping|delivery)|"
                        r"(?:extended|lifetime)\s+warranty)\b", re.I)


class TerminalFrontierSeller(EvidenceSeller):
    """F1: terminal full projected budget instead of floor-half/ordinary cap."""
    @staticmethod
    def _text_conflict(message, items):
        return EvidenceSeller._text_conflict(message, items) or bool(CONDITIONS.search(message.get("text", "")))

    def _final_offer(self, eligible, repaired):
        maximum = sum(math.floor(self.store[s]["price"]) * q for s, q in self.scope.items())
        budget = min(decimal(maximum), decimal(self.forecast["projected_total"]))
        offer = self._allocate_budget(self.scope, budget)
        if offer is None:
            raise AssertionError("Frontier allocation failed")
        return offer, False


class CurveSeller(TerminalFrontierSeller):
    """F2: predict one buyer response ahead; charge terminal rejection risk."""
    def start(self, negotiation_id):
        super().start(negotiation_id)
        self.observations = []
        self.observation_scope = None
        self.selected_final_offer = None
        self.pending_scope_change = False

    def _decide(self, message):
        if isinstance(message, dict) and self.scope:
            if (message.get("type") == "message" and isinstance(message.get("text"), str)
                    and CHANGE_CUE.search(message["text"])):
                self.pending_scope_change = True
            elif (message.get("type") in ("request", "counter")
                  and self._proposed_scope(message.get("items")) is not None):
                self.pending_scope_change = False
        return super()._decide(message)

    def _observe_bid(self, items):
        signature = tuple(sorted(self.scope.items())) if self.scope else None
        if signature != self.observation_scope:
            self.observations = []
            self.observation_scope = signature
        super()._observe_bid(items)
        if self.bid_history and self.bid_history[-1]["turn"] == self.turn:
            observed = dict(self.bid_history[-1], weak=getattr(self, "quantity_signal", False))
            if not self.observations or self.observations[-1]["turn"] != self.turn:
                self.observations.append(observed)
                self.observations = self.observations[-10:]

    def _totals(self):
        minimum = sum(self.floors[s] * q for s, q in self.scope.items())
        maximum = sum(math.floor(self.store[s]["price"]) * q for s, q in self.scope.items())
        cost = sum(self.store[s]["cost"] * q for s, q in self.scope.items())
        potential = sum(min(q, self.store[s]["stock"]) * (self.store[s]["price"] - self.store[s]["cost"])
                        for s, q in self.original_scope.items())
        return minimum, maximum, cost, max(0, potential)

    def _belief(self):
        _, maximum, _, _ = self._totals()
        noise = max(1., sum(self.scope.values()), .001 * maximum)
        return forecast(self.observations, self.turn + 1, maximum, noise)

    def _options(self, belief, minimum, maximum, lower=None):
        budgets = {float(minimum), float(belief.get("latest_total", minimum))}
        for model in belief.get("predictions", []):
            budgets.update(model["total"] + scale * model["uncertainty"] for scale in (-1., -.5, 0., .5))
        seen = set()
        for budget in sorted(budgets):
            budget = min(maximum, max(minimum, budget))
            offer = self._allocate_budget(self.scope, decimal(budget), minimum_prices=lower)
            if offer is None:
                continue
            total = sum(line["qty"] * line["unit_price"] for line in offer)
            key = tuple(line["unit_price"] for line in offer)
            if key not in seen:
                seen.add(key)
                yield offer, total

    def _choose_final(self, belief):
        minimum, maximum, cost, potential = self._totals()
        if not potential or not belief.get("predictions") or self.pending_scope_change:
            return None, None
        age = self.turn - belief["latest_turn"]
        if (age > 1 or not self.bid_history
                or (belief["reason"] == "stalled_or_reversed" and belief["latest_total"] < minimum)):
            return None, None
        best, details, value = None, None, 0.
        for offer, total in self._options(belief, minimum, maximum):
            q = support(belief, total, stale=age > 0, weak=self.observations[-1].get("weak", False))
            expected = q * (total - cost) / potential - (1 - q) * .25
            if expected > value + 1e-12:
                best, value = offer, expected
                details = {"price": total, "modeled_support": q, "expected_score": expected,
                           "stale_turns": age, "rejection_penalty": .25}
        return best, details

    def _final_projection(self):
        belief = self._belief()
        self.selected_final_offer, choice = self._choose_final(belief)
        minimum, _, _, _ = self._totals()
        info = {"reason": belief["reason"], "floor_total": str(minimum),
                "latest_turn": belief.get("latest_turn"), "latest_total": str(belief.get("latest_total")),
                "previous_turn": self.observations[-2]["turn"] if len(self.observations) > 1 else None,
                "previous_total": str(self.observations[-2]["total"]) if len(self.observations) > 1 else None,
                "projected_total": str(sum(m["weight"] * m["total"] for m in belief.get("predictions", []))),
                "belief": belief, "choice": choice, "weak_quantity_signal": getattr(self, "quantity_signal", False)}
        return self.selected_final_offer is not None, info

    def _final_offer(self, eligible, repaired):
        return deepcopy(self.selected_final_offer), False


class DeadlineCurveSeller(CurveSeller):
    """Reserve the last seller turn for exact-current acceptance or walking.

    The existing forecast may price an ordinary counter one turn earlier.
    Rejection therefore still leaves a seller turn for a terminal action.
    """
    allow_final_projection = False

    def _final_projection(self):
        if self.turn >= self.policy["max_rounds"]:
            return False, {"reason": "deadline_accept_or_walk"}
        return super()._final_projection()

    def _decide(self, message):
        action, reason, eligible, repaired = super()._decide(message)
        if (self.policy["max_rounds"] > 1
                and self.turn == self.policy["max_rounds"] - 1
                and action["type"] == "offer"
                and reason in {"reference_counter", "scope_unchanged_counter"}):
            self.projection_eligible, self.forecast = self._final_projection()
            if self.projection_eligible:
                offer, _ = self._final_offer(eligible, None)
                self.prices = {line["sku"]: line["unit_price"] for line in offer}
                self.last_offer = deepcopy(offer)
                self.projection_emitted = True
                return ({"type": "offer", "items": offer, "text": offer_text(offer)},
                        "penultimate_projection_offer", eligible, False)
        return action, reason, eligible, repaired


class ProfitSeller(CurveSeller):
    """F3: compare certain current profit with uncertain counter/continuation."""
    def _valid_bid_action(self, message, items):
        if self.turn >= self.policy["max_rounds"] or self._is_firm(message.get("text", "")):
            return {"type": "accept", "text": ACCEPT_TEXT}, "certain_current_profit"
        minimum, maximum, cost, _ = self._totals()
        bid = sum(decimal(i["unit_price"]) * i["qty"] for i in items)
        lower = {i["sku"]: math.ceil(i["unit_price"]) for i in items}
        if any(lower[s] > math.floor(self.store[s]["price"]) for s in lower):
            return {"type": "accept", "text": ACCEPT_TEXT}, "fractional_current_profit"
        minimum = sum(lower[s] * q for s, q in self.scope.items())
        belief = self._belief()
        if not belief.get("predictions"):
            high = min(float(maximum), float(bid) + .06 * maximum)
            belief = {"latest_total": float(bid), "latest_turn": self.turn,
                      "reason": "opening_uniform_prior", "predictions": [{"model": "opening_prior",
                      "total": (float(bid) + high) / 2, "uncertainty": max(1., (high - float(bid)) / 2), "weight": 1.}]}
        current_profit = float(bid) - cost
        remaining = self.policy["max_rounds"] - self.turn
        survival = .9 * remaining / max(1, self.policy["max_rounds"] - 1)
        best, details, best_value = None, None, current_profit + 1.
        for offer, total in self._options(belief, minimum, maximum, lower):
            if total <= float(bid):
                continue
            q = support(belief, total, weak=getattr(self, "quantity_signal", False))
            value = q * (total - cost) + (1 - q) * survival * .95 * current_profit
            if value > best_value + 1e-12:
                best, best_value = offer, value
                details = {"price": total, "modeled_support": q, "survival_assumption": survival,
                           "fallback_profit_assumption": .95 * current_profit, "expected_profit": value,
                           "certain_profit": current_profit}
        if best is None:
            return {"type": "accept", "text": ACCEPT_TEXT}, "certain_current_profit"
        self.prices = {line["sku"]: line["unit_price"] for line in best}
        self.last_offer = deepcopy(best)
        self.forecast = {"reason": "accept_vs_counter", "belief": belief, "choice": details}
        return {"type": "offer", "items": best, "text": offer_text(best)}, "expected_profit_counter"
