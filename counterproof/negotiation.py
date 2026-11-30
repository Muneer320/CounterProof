"""The active seller: bounded price probes, bid forecasts and bundle recovery."""
from copy import deepcopy
from decimal import Decimal, ROUND_FLOOR
import math
import re

from .opponent import forecast, support
from .policy import decimal, is_number, validate_items
from .protocol import ProtocolSeller, ACCEPT_TEXT, CHANGE_CUE, offer_text

FIRM = re.compile(r"\b(?:final|firm|last\s+offer|take\s+it\s+or\s+leave\s+it|not\s+a\s+rupee\s+more|cannot\s+increase|can't\s+increase)\b", re.I)
SPENDING_LIMIT = re.compile(
    r"\b(?:(?:hard|fixed|binding|absolute)[ \t]+(?:budget|cap|ceiling|limit|authori[sz]ation)"
    r"(?:[ \t]+(?:is|of|at))?|(?:budget|cap|ceiling|limit|authori[sz]ation)[ \t]+(?:ends?|stops?)[ \t]+at|"
    r"(?:cannot|can't|will[ \t]+not|won't)[ \t]+(?:exceed|go[ \t]+(?:above|over)|(?:pay|spend)[ \t]+more(?:[ \t]+than)?))"
    r"[ \t]*(?:exactly[ \t]+)?(?:INR[ \t]*|Rs\.?[ \t]*|₹[ \t]*)?"
    r"(?P<amount>(?:\d{1,3}(?:,\d{2,3})+|\d+)(?:\.\d+)?)(?![\w]|[.,]\d)", re.I)
CONDITIONS = re.compile(r"\b(?:subject\s+to|provided(?:\s+that)?|on\s+condition|conditional\s+on|"
                        r"contingent\s+(?:on|upon)|only\s+if|"
                        r"if\s+you\s+(?:include|provide|cover|throw)|free\s+(?:shipping|delivery)|(?:shipping|delivery)\s+included|"
                        r"(?:extended|lifetime)\s+warranty)\b", re.I)


class Seller(ProtocolSeller):
    """Price only from the store policy and observable buyer messages."""

    max_probes = 2
    probe_multiplier = 4

    def start(self, negotiation_id):
        super().start(negotiation_id)
        self.observations = []
        self.observation_scope = None
        self.selected_final_offer = None
        self.pending_scope_change = False
        self.probes = 0
        self.last_clean_bid = None
        self.plateau_previous = None
        self.deferred_concessions = 0

    def respond(self, message):
        self.quantity_signal = False
        return super().respond(message)

    @staticmethod
    def _text_conflict(message, items):
        return ProtocolSeller._text_conflict(message, items) or bool(CONDITIONS.search(message.get("text", "")))

    def _decide(self, message):
        previous_prices = dict(self.prices)
        previous_scope = dict(self.scope or {})
        action, reason, eligible, emitted = self._transaction_decision(message)
        if (action["type"] != "offer"
                or reason not in {"reference_counter", "scope_unchanged_counter"}
                or previous_scope != self.scope):
            self.deferred_concessions = 0
            return action, reason, eligible, emitted
        items, recent = message.get("items"), self.observations[-4:]
        comparable = (message.get("type") in {"request", "counter"}
                      and self._scope_matches(items, self.scope)
                      and all(is_number(i.get("unit_price")) and i["unit_price"] > 0 for i in items)
                      and not self.pending_scope_change and not self._text_conflict(message, items)
                      and len(recent) >= 2 and recent[-1]["turn"] == self.turn
                      and recent[-2]["turn"] == self.turn - 1
                      and not any(point.get("weak") for point in recent))
        urgent = self._is_firm(message.get("text", ""))
        deltas = [b["total"] - a["total"] for a, b in zip(recent, recent[1:])]
        accelerating = (len(recent) == 4
                        and [p["turn"] for p in recent] == list(range(self.turn - 3, self.turn + 1))
                        and 0 < deltas[0] < deltas[1] < deltas[2])
        minimum = sum(self.floors[sku] * qty for sku, qty in self.scope.items())
        if comparable and not urgent and accelerating and recent[-1]["total"] < minimum:
            # Defer the concession; do not discard it if progress later stalls.
            self.prices = previous_prices
            self.deferred_concessions += 1
            reason = "accelerating_bid_hold"
        elif self.deferred_concessions and (urgent or comparable and recent[-1]["total"] <= recent[-2]["total"]):
            for _ in range(self.deferred_concessions):
                self.prices = self._next_prices()
            self.deferred_concessions = 0
            reason = "deferred_concession_catchup"
        else:
            return action, reason, eligible, emitted
        offer = [{"sku": sku, "qty": qty, "unit_price": self.prices[sku]}
                 for sku, qty in self.scope.items()]
        self.last_offer = deepcopy(offer)
        return {"type": "offer", "items": offer, "text": offer_text(offer)}, reason, eligible, emitted

    def _transaction_decision(self, message):
        if isinstance(message, dict) and self.scope:
            if (message.get("type") == "message" and isinstance(message.get("text"), str)
                    and CHANGE_CUE.search(message["text"])):
                self.pending_scope_change = True
            elif (message.get("type") in ("request", "counter")
                  and self._proposed_scope(message.get("items")) is not None):
                self.pending_scope_change = False
        # A repeated budget can justify a new allocation, never an acceptance.
        previous = self.plateau_previous
        self.plateau_previous = None
        previous_prices = dict(self.prices)
        action, reason, eligible, repair_emitted = super()._decide(message)
        recovered = self._clean_active_quote(message, action, reason, previous_prices)
        if recovered is not None:
            return recovered, "clean_active_basket_quote", eligible, repair_emitted
        if (self.turn >= self.policy["max_rounds"] or action["type"] != "offer"
                or reason not in {"reference_counter", "scope_unchanged_counter"}
                or self.pending_scope_change or not eligible
                or message.get("type") not in {"request", "counter"}
                or not self._scope_matches(message.get("items"), self.scope)
                or self._text_conflict(message, message["items"])):
            return action, reason, eligible, repair_emitted
        current = {"turn": self.turn, "scope": dict(self.scope),
                   "total": sum(line["qty"] * decimal(line["unit_price"]) for line in message["items"])}
        self.plateau_previous = current
        same_scope = (previous is not None and previous["turn"] == self.turn - 1
                      and previous["scope"] == current["scope"])
        stated_limit = same_scope and (self._is_firm(message.get("text", ""))
                                       or self._at_spending_limit(message, message["items"]))
        repeated = same_scope and abs(current["total"] - previous["total"]) <= sum(self.scope.values())
        if not (repeated or stated_limit):
            return action, reason, eligible, repair_emitted
        usable, offer = self._repair_offer(message["items"], self.scope)
        if not usable or offer is None:
            return action, reason, eligible, repair_emitted
        total = sum(line["qty"] * line["unit_price"] for line in offer)
        old_total = sum(line["qty"] * line["unit_price"] for line in action["items"])
        if total >= old_total:
            return action, reason, eligible, repair_emitted
        self.prices = {line["sku"]: line["unit_price"] for line in offer}
        self.last_offer = deepcopy(offer)
        reason = "stated_limit_bundle_quote" if stated_limit else "repeated_total_bundle_quote"
        self.forecast = {"reason": reason, "observed_total": str(current["total"]),
                         "quoted_total": total, "quote_turn": self.turn}
        return ({"type": "offer", "items": offer, "text": offer_text(offer)}, reason, True, True)

    def _clean_active_quote(self, message, action, reason, previous_prices):
        """Repair noisy structured bids only by offering explicit current terms."""
        if (self.turn >= self.policy["max_rounds"] or self.pending_scope_change
                or action["type"] != "offer"
                or reason not in {"reference_counter", "scope_unchanged_counter"}
                or message.get("type") not in {"request", "counter"}):
            return None
        items = message.get("items")
        if not isinstance(items, list):
            return None
        active, seen, noisy = [], set(), False
        for item in items:
            if not isinstance(item, dict) or not isinstance(item.get("sku"), str):
                return None
            sku = item["sku"]
            if sku not in self.scope:
                noisy = True
                continue
            if sku in seen or type(item.get("qty")) is not int or item["qty"] != self.scope[sku]:
                return None
            seen.add(sku)
            price = item.get("unit_price")
            if isinstance(price, str):
                # Only unambiguous INR notation; never infer a locale or exponent.
                match = re.fullmatch(r"\s*(?:INR\s*|Rs\.?\s*|₹\s*)?([0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.([0-9]{1,2}))?\s*", price, re.I)
                if match is None:
                    return None
                price = float(match[1].replace(",", "") + ("." + match[2] if match[2] else ""))
                noisy = True
            if not is_number(price):
                return None
            active.append({"sku": sku, "qty": item["qty"], "unit_price": price})
        if (not noisy or seen != set(self.scope) or validate_items(active, self.store, self.policy)
                or self._text_conflict(message, active)):
            return None
        # A fresh quote excludes junk; only the buyer's next agreement can bind it.
        offer = [dict(i, unit_price=min(max(i["unit_price"], self.prices[i["sku"]]),
                                       previous_prices.get(i["sku"], self.prices[i["sku"]])))
                 for i in active]
        self.prices = {i["sku"]: i["unit_price"] for i in offer}
        self.last_offer = deepcopy(offer)
        return {"type": "offer", "items": offer, "text": offer_text(offer)}

    def _is_firm(self, text):
        # Negated finality is not an instruction to stop bargaining. This is a
        # small behavior signal, not arbitrary natural-language comprehension.
        cleaned = re.sub(r"\b(?:not|isn't|is\s+not)\s+(?:(?:my|a|the)\s+)?(?:final|firm|last\s+offer)\b", "", text, flags=re.I)
        cleaned = re.sub(r"\b(?:do\s+not|don't|not)\s+take\s+it\s+or\s+leave\s+it\b", "", cleaned, flags=re.I)
        cleaned = re.sub(r"\b(?:no|don't\s+need\s+an?|do\s+not\s+need\s+an?)\s+immediate\s+decision(?:\s+required)?\b", "", cleaned, flags=re.I)
        cleaned = re.sub(r"\b(?:not|isn't|am\s+not)\s+ready\s+to\s+(?:buy|order|pay|purchase)(?:\s+(?:now|today|immediately))?\b", "", cleaned, flags=re.I)
        deferred_purchase = bool(re.search(
            r"\b(?:(?:not|isn't|am\s+not)\s+ready\s+to\s+(?:buy|order|pay|purchase)|"
            r"not\s+(?:buying|ordering|paying|purchasing)|"
            r"ready\s+to\s+(?:buy|order|pay|purchase)\s+(?:next\s+\w+|tomorrow|later))\b", text, re.I))
        immediate_purchase = not deferred_purchase and bool(re.search(
            r"\b(?:buy|purchase|order|pay|collect|pick\s+up)\b[^\n.!?;]{0,24}\b(?:now|today|immediately|right\s+away)\b", cleaned, re.I))
        return (bool(FIRM.search(cleaned)) or bool(re.search(
            r"\b(?:immediate\s+decision|(?:only\s+)?one\s+(?:response|chance)|decide\s+now|"
            r"cannot\s+wait|can't\s+wait|no\s+(?:more|further)\s+(?:rounds|negotiation))\b", cleaned, re.I)) or immediate_purchase)

    @staticmethod
    def _at_spending_limit(message, items):
        """Use only an explicit whole-basket ceiling reached by the current bid."""
        text, amounts = message.get("text", ""), []
        for match in SPENDING_LIMIT.finditer(text):
            prefix = re.split(r"[.!?;\n]", text[max(0, match.start() - 96):match.start()])[-1]
            if (re.search(r"\b(?:no|not|without|isn't|is\s+not)\s+(?:(?:a|my|any)\s+)?$", prefix, re.I)
                    or re.search(r"\b(?:if|suppose|assuming|said|says|stated|quoted|reported|"
                                 r"(?:do\s+not|don't|didn't)\s+(?:have|mean)|"
                                 r"(?:not|never)\s+(?:saying|claiming)|per[- ](?:unit|item))\b", prefix, re.I)):
                continue
            # Read the rest of this clause: a comma must not hide "per item".
            suffix = re.split(r"[.!?;\n]", text[match.end():], maxsplit=1)[0].strip(" ,\t")
            suffix = re.sub(r"^(?:INR|rupees?|Rs)\b[ ,\t]*", "", suffix, flags=re.I)
            basket = re.fullmatch(r"(?:in\s+total|total|all[- ]in|for\s+(?:(?:this|the|our|my)\s+)?"
                                  r"(?:(?:entire|whole|full)\s+)?(?:basket|order|bundle|package))", suffix, re.I)
            single = (sum(line["qty"] for line in items) == 1
                      and re.fullmatch(r"(?:each|per\s+(?:item|unit)|for\s+this\s+\w+(?:[ -]\w+){0,3})", suffix, re.I))
            if suffix and not basket and not single:
                return False
            amounts.append(decimal(match["amount"].replace(",", "")))
        total = sum(decimal(line["unit_price"]) * line["qty"] for line in items)
        return bool(amounts) and all(amount == total for amount in amounts)

    def _valid_bid_action(self, message, items):
        current = {line["sku"]: decimal(line["unit_price"]) for line in items}
        prior = self.last_clean_bid
        self.last_clean_bid = {"turn": self.turn, "scope": dict(self.scope), "prices": current}
        clean_early = (self.policy["max_rounds"] > 2 and self.turn < self.policy["max_rounds"]
                       and self.probes == 0)
        rising_followup = (self.max_probes > 1 and self.probes == 1
                           and self.turn < self.policy["max_rounds"] and prior is not None
                           and prior["turn"] == self.turn - 1 and prior["scope"] == self.scope
                           and all(current[s] >= prior["prices"][s] for s in self.scope)
                           and any(current[s] > prior["prices"][s] for s in self.scope))
        urgent = self._is_firm(message.get("text", "")) or self._at_spending_limit(message, items)
        if (not urgent and (clean_early or rising_followup)
                and all(current[s] < self.prices[s] for s in self.scope)):
            gap_share = Decimal("0.25") if self.probes == 0 else Decimal("0.125")
            list_share = Decimal("0.02") if self.probes == 0 else Decimal("0.01")
            prices = {s: int((current[s] + min(gap_share * (self.prices[s] - current[s]),
                                               list_share * decimal(self.store[s]["price"])))
                             .to_integral_value(rounding=ROUND_FLOOR)) for s in self.scope}
            # No token probe that accidentally undercuts an offered fraction.
            if all(prices[s] >= current[s] for s in self.scope) and any(prices[s] > current[s] for s in self.scope):
                # Scale the rounded probe, so fractional bids retain the original bound.
                base_prices = prices
                prices = {s: min(self.prices[s], math.floor(current[s] + self.probe_multiplier *
                          (base_prices[s] - current[s]))) for s in self.scope}
                reciprocal = self.probes == 1
                if reciprocal:
                    # Keep the second requested concession proportional to the buyer's last move.
                    caps = {s: math.floor(current[s] + (current[s] - prior["prices"][s]) / 2)
                            for s in self.scope}
                    prices = {line["sku"]: max(line["unit_price"], min(prices[line["sku"]], caps[line["sku"]]))
                              for line in items}
                    if not any(decimal(prices[s]) > current[s] for s in self.scope):
                        return {"type": "accept", "text": ACCEPT_TEXT}, "valid_current_bid"
                increased = any(prices[s] > base_prices[s] for s in self.scope)
                self.probes += 1
                self.prices = prices
                offer = [{"sku": s, "qty": q, "unit_price": prices[s]} for s, q in self.scope.items()]
                self.last_offer = deepcopy(offer)
                reason = "reciprocal_profit_probe" if reciprocal else "larger_bounded_profit_probe" if increased else "bounded_profit_probe"
                return {"type": "offer", "items": offer, "text": offer_text(offer)}, reason
        offer = self._supported_final_counter(message, items)
        if offer is not None:
            return {"type": "offer", "items": offer, "text": offer_text(offer)}, "supported_final_counter"
        return {"type": "accept", "text": ACCEPT_TEXT}, "valid_current_bid"

    def _supported_final_counter(self, message, items):
        """Compare a capped forecast quote with the certain profit from accepting."""
        text = message.get("text", "")
        if (self.turn != self.policy["max_rounds"] or self.pending_scope_change
                or self._is_firm(text)
                or re.search(r"\b(?:budget|cap|ceiling|limit|maximum|only|up\s+to|no\s+more|"
                             r"all\s+I\s+can\s+(?:pay|offer)|(?:cannot|can't)\s+afford\s+more|"
                             r"best\s+I\s+can\s+do|will\s+not\s+increase)\b", text, re.I)):
            return None
        recent = self.observations[-3:]
        if (len(recent) != 3 or any(p.get("weak") for p in recent)
                or [p["turn"] for p in recent] != list(range(self.turn - 2, self.turn + 1))
                or not recent[0]["total"] < recent[1]["total"] < recent[2]["total"]):
            return None
        eligible, details = self._final_projection()
        if not eligible:
            return None
        # Keep every line at or below its preceding ask and retain the forecast reserve.
        offer = [dict(i, unit_price=min(i["unit_price"], self.prices[i["sku"]]))
                 for i in self.selected_final_offer]
        quoted = sum(i["qty"] * i["unit_price"] for i in offer)
        current = sum(decimal(i["unit_price"]) * i["qty"] for i in items)
        _, _, cost, potential = self._totals()
        belief = details["belief"]
        q = support(belief, quoted, stale=False, weak=False)
        expected = q * (quoted - cost) / potential - (1 - q) * .25
        certain = float(current - decimal(cost)) / potential
        if quoted <= current or expected <= certain + 1e-12:
            return None
        choice = dict(details["choice"], price=quoted, modeled_support=q, expected_score=expected,
                      actual_price_reduction=details["choice"]["unshaded_price"] - quoted,
                      capped_by_previous_ask=True)
        self.forecast = dict(details, reason="supported_final_counter", choice=choice, certain_value=certain)
        self.prices = {i["sku"]: i["unit_price"] for i in offer}
        self.last_offer = deepcopy(offer)
        self.projection_eligible = self.projection_emitted = True
        return offer

    def _revised_scope_prices(self, message):
        items = message.get("items")
        if (self._scope_matches(items, self.scope)
                and not validate_items(items, self.store, self.policy)):
            # An explicit replacement offer is necessary for a changed scope,
            # but ordinary concessions must not undercut its executable bid.
            return {i["sku"]: max(self.prices[i["sku"]],
                    min(self.store[i["sku"]]["price"], math.ceil(i["unit_price"]))) for i in items}
        return self.prices

    def _observe_bid(self, items):
        signature = tuple(sorted(self.scope.items())) if self.scope else None
        if signature != self.observation_scope:
            self.observations = []
            self.observation_scope = signature
        self._observe_comparable_bid(items)
        if self.bid_history and self.bid_history[-1]["turn"] == self.turn:
            observed = dict(self.bid_history[-1], weak=getattr(self, "quantity_signal", False))
            if not self.observations or self.observations[-1]["turn"] != self.turn:
                self.observations.append(observed)
                self.observations = self.observations[-10:]

    def _observe_comparable_bid(self, items):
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

    def _options(self, belief, minimum, maximum):
        budgets = {float(minimum), float(belief.get("latest_total", minimum))}
        for model in belief.get("predictions", []):
            budgets.update(model["total"] + scale * model["uncertainty"] for scale in (-1., -.5, 0., .5))
        seen = set()
        for budget in sorted(budgets):
            budget = min(maximum, max(minimum, budget))
            offer = self._allocate_budget(self.scope, decimal(budget))
            if offer is None:
                continue
            total = sum(line["qty"] * line["unit_price"] for line in offer)
            key = tuple(line["unit_price"] for line in offer)
            if key not in seen:
                seen.add(key)
                yield offer, total

    def _rank_final_quotes(self, belief):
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

    def _choose_final(self, belief):
        offer, choice = self._rank_final_quotes(belief)
        if offer is None:
            return offer, choice
        minimum, maximum, cost, potential = self._totals()
        old_price = sum(line["qty"] * line["unit_price"] for line in offer)
        reserve = max(Decimal(2) * sum(self.scope.values()),
                      Decimal("0.005") * decimal(maximum))
        # The observed bid grid is an estimate, not an acceptance guarantee.
        totals = [point["total"] for point in self.observations]
        moves = [abs(b - a) for a, b in zip(totals, totals[1:])]
        if (len(totals) >= 3 and any(moves) and self.observations[-1]["turn"] == self.turn
                and not any(point.get("weak") for point in self.observations)
                and all(total == int(total) for total in totals)):
            resolution = Decimal(math.gcd(*(int(move) for move in moves))) / 2
            reserve = min(reserve, max(Decimal(sum(self.scope.values())),
                                       Decimal("0.00125") * decimal(maximum), resolution))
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

    def _final_offer(self):
        return deepcopy(self.selected_final_offer)
