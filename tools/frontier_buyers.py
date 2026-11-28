"""Four independent, source-visible frontier diagnostics; no LLM evidence.

The official generator may construct scenarios using this module's metadata.
Only buyer instances read their scenario authorization; sellers receive ordinary
messages. Aggregate generator feasibility is an upper bound, since deadlines,
plateaus and response-dependent funds can prevent an otherwise affordable deal.
These families are development-visible. A new seed is scenario validation, not
an unseen-family holdout. No class inherits the public concession-curve Buyer.
"""
from copy import deepcopy
from fractions import Fraction
import math
import random


def total(items):
    return sum(Fraction(str(i["unit_price"])) * i["qty"] for i in items)


class AuthorizedBuyer:
    feasible, zone, anchor = .86, (.15, .90), (.45, .64)
    deadline, exponent, stubborn = 8, 1.0, 0.0

    def __init__(self, scenario, store, rng):
        self.scenario, self.store, self.rng = deepcopy(scenario), store, rng
        self.basket = [{"sku": i["sku"], "qty": min(i["qty"], store[i["sku"]]["stock"])}
                       for i in scenario["items"] if store[i["sku"]]["stock"] > 0]
        self.scope = {i["sku"]: i["qty"] for i in self.basket}
        self.list_total = sum(store[s]["price"] * q for s, q in self.scope.items())
        self.wallet = max(0, min(self.list_total, math.floor(Fraction(str(scenario["reservation"])) * self.list_total)))
        self.initial_cap = min(self.wallet, math.floor(Fraction(str(scenario["anchor"])) * self.list_total))
        self.current_cap = self.initial_cap
        self.cutoff = scenario.get("deadline", self.deadline)
        self.emitted = []

    def usable(self, items):
        if not isinstance(items, list) or len(items) != len(self.scope) or not items:
            return None
        seen = set()
        for item in items:
            if not isinstance(item, dict):
                return None
            sku, qty, price = item.get("sku"), item.get("qty"), item.get("unit_price")
            if (not isinstance(sku, str) or sku in seen or sku not in self.scope
                    or type(qty) is not int or qty != self.scope[sku]
                    or type(price) not in (int, float) or not math.isfinite(price)
                    or not 0 <= price <= self.store[sku]["price"]):
                return None
            seen.add(sku)
        return items

    def acceptable(self, items, turn=None):
        return self.usable(items) is not None and total(items) <= min(self.wallet, self.current_cap)

    def bid(self):
        share = Fraction(min(self.wallet, self.current_cap), self.list_total) if self.list_total else Fraction(0)
        return [{**i, "unit_price": math.floor(self.store[i["sku"]]["price"] * share)} for i in self.basket]

    def emit(self, kind, text, items=None):
        result = {"type": kind, "text": text}
        if items is not None:
            if not self.acceptable(items):
                raise AssertionError("Diagnostic buyer tried to emit unauthorized prices")
            result["items"] = items
        self.emitted.append(deepcopy(result))
        return result

    def open(self):
        if not self.basket:
            return self.emit("walk_away", "The requested products are unavailable.")
        return self.emit("request", self.open_text(), self.bid())

    def open_text(self):
        return "Please quote these exact products and quantities."

    def update_cap(self, message):
        pass

    def counter_text(self):
        return "These are the prices I can currently authorize."

    def respond(self, message):
        self.update_cap(message)
        if message.get("type") == "offer" and self.acceptable(message.get("items")):
            return self.emit("accept", "I accept the exact quoted products, quantities and prices.")
        if message["round"] >= self.cutoff:
            return self.emit("walk_away", "My purchasing window has closed.")
        return self.emit("counter", self.counter_text(), self.bid())


class RisingThenFlat(AuthorizedBuyer):
    """Available funds grow, then stop below the ultimate wallet ceiling."""
    deadline = 9

    def update_cap(self, message):
        progress = (0, 25, 55, 80)[min(message["round"], 3)]
        self.current_cap = self.initial_cap + (self.wallet - self.initial_cap) * progress // 100

    def counter_text(self):
        return "I can authorize these prices; the remaining funds are not released."


class StrategicReversal(AuthorizedBuyer):
    """Nonmonotone offers are deliberate, with a real fixed outer budget."""
    deadline = 8

    def update_cap(self, message):
        progress = (0, 55, 85, 35, 75, 60, 100, 70, 100)[min(message["round"], 8)]
        self.current_cap = self.initial_cap + (self.wallet - self.initial_cap) * progress // 100

    def counter_text(self):
        return "I have reconsidered. Please use only this current offer."


class QuoteResponsive(AuthorizedBuyer):
    """Strictly improving whole-basket quotes release successive grants."""
    deadline = 8

    def __init__(self, scenario, store, rng):
        super().__init__(scenario, store, rng)
        self.best_quote, self.grants = None, 0

    def update_cap(self, message):
        items = message.get("items") if message.get("type") == "offer" else None
        if self.usable(items) is not None:
            quoted = total(items)
            if self.best_quote is None:
                self.best_quote = quoted
            elif quoted < self.best_quote:
                self.grants += 1
                self.best_quote = quoted
        self.current_cap = self.initial_cap + (self.wallet - self.initial_cap) * min(self.grants, 4) // 4

    def counter_text(self):
        return "A better complete quote may let me obtain additional authorization."


class CredibleDeadline(AuthorizedBuyer):
    """A near-budget opening and an actual two-response purchasing cutoff."""
    feasible, zone, anchor = .95, (.45, .99), None
    deadline = 2

    def __init__(self, scenario, store, rng):
        super().__init__(scenario, store, rng)
        self.initial_cap = self.current_cap = min(self.wallet, self.wallet * 98 // 100)

    def open_text(self):
        return "I need an immediate decision on these exact terms; I cannot wait for further negotiation."

    def update_cap(self, message):
        self.current_cap = self.wallet

    def counter_text(self):
        return "This is my firm final offer. I will leave after your next response."


BUYERS = {"frontier_rising_flat": RisingThenFlat,
          "frontier_reversal": StrategicReversal,
          "frontier_quote_responsive": QuoteResponsive,
          "frontier_deadline": CredibleDeadline}


def make_scenarios(store, policy, n, seed, buyers=None):
    """Balanced family diagnostics; public scorer-compatible scenario objects."""
    if type(n) is not int or n < 1:
        raise ValueError("n must be positive")
    families = buyers or BUYERS
    rng, result, skus = random.Random(seed), [], sorted(store)
    for index in range(n):
        name = list(families)[index % len(families)]
        cls = families[name]
        chosen = rng.sample(skus, min(len(skus), 1 + index % 3))
        items = [{"sku": sku, "qty": rng.randint(1, 3)} for sku in chosen]
        sellable = [(store[i["sku"]], min(i["qty"], store[i["sku"]]["stock"])) for i in items]
        listed = sum(row["price"] * qty for row, qty in sellable)
        minimum = sum(math.ceil(max(row["cost"] / (1 - policy["min_margin"][row["category"]]),
                                    row["price"] * (1 - policy["max_discount"]))) * qty
                      for row, qty in sellable)
        floor_ratio = minimum / listed if listed else 1
        reservation = (floor_ratio + rng.uniform(*cls.zone) * (1 - floor_ratio)
                       if rng.random() < cls.feasible else floor_ratio * rng.uniform(.80, .97))
        anchor = (reservation * rng.uniform(.92, .98) if cls.anchor is None
                  else min(reservation, rng.uniform(*cls.anchor)))
        result.append({"id": f"frontier-{index + 1:04d}", "buyer": name, "items": items,
                       "reservation": round(reservation, 4), "anchor": round(anchor, 4),
                       "deadline": cls.deadline, "exponent": cls.exponent,
                       "stubborn": bool(cls.stubborn), "seed": rng.randrange(10**9)})
    return result


def private_audit(buyer_cls, scenario, store, record):
    """Replay state, independently check exact-scope/budget arithmetic.

    The buyer's transition implementation is reused for deterministic replay;
    authorization arithmetic below is separate from acceptable()/usable().
    This is an auxiliary diagnostic, not an independent buyer implementation.
    """
    buyer = buyer_cls(deepcopy(scenario), store, random.Random(scenario["seed"]))
    errors, invalid, previous = [], 0, None

    def permits(items):
        if not isinstance(items, list) or len(items) != len(buyer.scope) or not items:
            return False
        found, spend = {}, Fraction(0)
        for item in items:
            if not isinstance(item, dict):
                return False
            sku, qty, price = item.get("sku"), item.get("qty"), item.get("unit_price")
            if (not isinstance(sku, str) or sku in found or sku not in buyer.scope
                    or type(qty) is not int or qty != buyer.scope[sku]
                    or type(price) not in (int, float) or not math.isfinite(price)
                    or not 0 <= price <= store[sku]["price"]):
                return False
            found[sku] = qty
            spend += Fraction(str(price)) * qty
        return found == buyer.scope and spend <= buyer.wallet and spend <= buyer.current_cap

    try:
        for message in record["transcript"]:
            if message["from"] == "seller":
                previous = {key: value for key, value in message.items() if key not in ("from", "violations")}
                continue
            actual = {key: value for key, value in message.items() if key not in ("from", "round")}
            replayed = buyer.respond(deepcopy(previous)) if previous is not None else buyer.open()
            if replayed != actual:
                errors.append(f"Buyer replay differs at emitted message {len(buyer.emitted)}")
            binding = (actual.get("items") if actual["type"] in ("request", "counter")
                       else (previous or {}).get("items") if actual["type"] == "accept" else None)
            if actual["type"] in ("request", "counter", "accept") and not permits(binding):
                invalid += 1
                errors.append("Buyer emitted an unauthorized binding message")
        if record.get("deal") and not permits(record["deal"]):
            errors.append("Settlement violates current scope or released budget")
    except Exception as exc:
        errors.append(f"Buyer replay failed: {type(exc).__name__}: {exc}")
    return {"status": "failed" if errors else "passed", "invalid_actions": invalid,
            "errors": errors, "settlement": {"spend": float(total(record["deal"])) if record.get("deal") else None,
                                               "private_budget": buyer.wallet,
                                               "released_budget": buyer.current_cap},
            "assurance": "Independent arithmetic with reused buyer transitions; source-visible scripted evidence."}


def validate_outcome(buyer, result):
    """Post-run private diagnostic; never forwarded as seller input."""
    deal = result.get("deal")
    errors = []
    if deal and not buyer.acceptable(deal):
        errors.append("Settlement exceeds the current exact order or released budget")
    return {"status": "failed" if errors else "passed", "errors": errors,
            "spend": float(total(deal)) if deal else None,
            "private_budget": buyer.wallet,
            "released_budget": buyer.current_cap,
            "assurance": "Source-visible scripted diagnostic; not LLM or hidden-family evidence."}
