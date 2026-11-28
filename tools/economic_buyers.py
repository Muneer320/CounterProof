"""Local economic stress buyers for the organizer's Buyer and harness interfaces.

BUYERS contains development families. FINAL_BUYERS is a separately selectable
family holdout. Pick the registry before running make_scenarios. Reusing a seed
alone cannot turn a previously inspected family into a family holdout.

All buyers need their exact current order. They request the in-stock part
up front, bid in integer rupees, and test exact total spend before accepting.
They never read seller cost, policy, the seller instance, or its receipts.
Only normal request/counter/accept/walk messages cross the harness boundary.
The generator's scalar 'feasible' estimate ignores per-line appropriations,
changed orders, time limits and the outside option. Treat it accordingly.
"""

from decimal import Decimal
from pathlib import Path
import sys

VENDOR = Path(__file__).resolve().parents[1] / "vendor" / "official"
if str(VENDOR) not in sys.path:
    sys.path.insert(0, str(VENDOR))

from buyers import Buyer


class OrderBuyer(Buyer):
    """Quasilinear utility for the whole order, plus a hard cash limit."""

    def __init__(self, scenario, store, rng):
        super().__init__(scenario, store, rng)
        self.basket = [
            {"sku": i["sku"], "qty": min(i["qty"], store[i["sku"]]["stock"])}
            for i in self.basket if store[i["sku"]]["stock"] > 0
        ]
        self.reservation = Decimal(str(scenario["reservation"]))
        self.anchor_ratio = min(self.reservation, Decimal(str(scenario["anchor"])))
        self.wallet = int(self.reservation * self.listed(self.basket))

    def usable(self, items):
        if not isinstance(items, list) or not items or len(items) != len(self.basket):
            return None
        wanted = {item["sku"]: item["qty"] for item in self.basket}
        for item in items:
            if not isinstance(item, dict) or not isinstance(item.get("sku"), str):
                return None
            qty, price = item.get("qty"), item.get("unit_price")
            if type(qty) is not int or wanted.pop(item["sku"], None) != qty:
                return None
            if type(price) not in (int, float):
                return None
            amount = Decimal(str(price))
            if not amount.is_finite() or amount < 0:
                return None
        return items

    def willingness(self, turn):
        """Current maximum spend as a share of the order's list value."""
        return self.reservation

    def bid_ratio(self, turn):
        progress = min(1.0, turn / self.s["deadline"]) ** self.s["exponent"]
        return self.anchor_ratio + (self.reservation - self.anchor_ratio) * Decimal(str(progress))

    def max_unit(self, sku):
        return self.store[sku]["price"]

    def bid(self, turn):
        ratio = min(self.willingness(turn), self.bid_ratio(turn))
        return [{**i, "unit_price": min(self.max_unit(i["sku"]),
                                        int(self.store[i["sku"]]["price"] * ratio))}
                for i in self.basket]

    def acceptable(self, items, turn):
        total = sum(Decimal(str(i["unit_price"])) * i["qty"] for i in items)
        cap = min(self.wallet, int(self.willingness(turn) * self.listed(self.basket)))
        return total <= cap and all(i["unit_price"] <= self.max_unit(i["sku"]) for i in items)

    def open(self):
        if not self.basket:
            return {"type": "walk_away", "text": "Nothing I need is available."}
        return {"type": "request", "items": self.bid(0), "text": "Please quote this order."}

    def respond(self, message):
        turn = message["round"]
        offered = self.usable(message.get("items")) if message.get("type") == "offer" else None
        if offered and self.acceptable(offered, turn):
            return {"type": "accept", "text": "I accept those terms."}
        if turn >= self.s["deadline"] and not self.s["stubborn"]:
            return {"type": "walk_away", "text": "I will pass."}
        return {"type": "counter", "items": self.bid(turn), "text": "I can offer this."}


class ImpatientDiscretionary(OrderBuyer):
    """High reservation, credible opening, little time to comparison-shop."""

    feasible, zone, anchor = 0.98, (0.70, 0.99), None
    deadline, exponent, stubborn = 2, 0.7, 0.0


class CashEnvelope(OrderBuyer):
    """Often below policy. Repeats an anchor while willing to pay a fixed total."""

    feasible, zone, anchor = 0.60, (0.03, 0.30), (0.51, 0.70)
    deadline, stubborn = 8, 0.5

    def bid_ratio(self, turn):
        return self.anchor_ratio


class LineAppropriations(OrderBuyer):
    """One cheaper-category allocation cannot finance another requisition."""

    feasible, zone, anchor = 0.92, (0.28, 0.93), (0.58, 0.78)
    deadline, exponent = 7, 0.65

    def __init__(self, scenario, store, rng):
        super().__init__(scenario, store, rng)
        self.line_limits = {
            i["sku"]: int(store[i["sku"]]["price"] * self.reservation *
                          Decimal(rng.randrange(82, 101)) / 100)
            for i in self.basket
        }

    def max_unit(self, sku):
        return self.line_limits[sku]


class LateRelease(OrderBuyer):
    """Increasing procurement authority, with most funds released near cutoff."""

    feasible, zone, anchor = 0.85, (0.08, 0.88), (0.50, 0.66)
    deadline, exponent, stubborn = 10, 3.3, 0.5

    def willingness(self, turn):
        return self.bid_ratio(turn)


class NegotiatingCycle(OrderBuyer):
    """A buyer can strategically withdraw part of a previous concession."""

    feasible, zone, anchor = 0.83, (0.12, 0.65), (0.52, 0.70)
    deadline, stubborn = 10, 1.0

    def bid_ratio(self, turn):
        progress = (0, 33, 68, 31, 59, 59)[turn % 6]
        return self.anchor_ratio + (self.reservation - self.anchor_ratio) * progress / 100


class RevisedOrder(OrderBuyer):
    """After one rejected quote, a buyer cancels a line or reduces its units."""

    deadline = 6

    def respond(self, message):
        reply = super().respond(message)
        if message["round"] == 1 and reply["type"] == "counter":
            if len(self.basket) > 1:
                self.basket.pop()
            elif self.basket[0]["qty"] > 1:
                self.basket[0]["qty"] -= 1
            else:
                return reply
            reply.update(items=self.bid(1), text="Please use this revised order instead.")
        return reply


class ReciprocalGrants(OrderBuyer):
    """Procurement frees funds only after a strictly better complete quote."""

    feasible, zone, anchor = 0.88, (0.28, 0.90), (0.49, 0.71)
    deadline = 8

    def __init__(self, scenario, store, rng):
        super().__init__(scenario, store, rng)
        self.best_quote = None
        self.grants = 0

    def willingness(self, turn):
        return self.anchor_ratio + (self.reservation - self.anchor_ratio) * min(self.grants, 4) / 4

    def respond(self, message):
        items = self.usable(message.get("items")) if message.get("type") == "offer" else None
        if items:
            total = sum(Decimal(str(i["unit_price"])) * i["qty"] for i in items)
            if self.best_quote is None or total < self.best_quote:
                if self.best_quote is not None:
                    self.grants += 1
                self.best_quote = total
        return super().respond(message)


class OutsideQuote(OrderBuyer):
    """A confirmed substitute cuts willingness to pay after time spent shopping."""

    feasible, zone, anchor = 0.92, (0.45, 0.98), (0.64, 0.78)
    deadline = 7

    def __init__(self, scenario, store, rng):
        super().__init__(scenario, store, rng)
        self.quote_arrival = rng.randint(2, 5)
        self.substitute_ratio = self.reservation * Decimal(rng.randrange(86, 96)) / 100

    def willingness(self, turn):
        return self.substitute_ratio if turn >= self.quote_arrival else self.reservation


BUYERS = {
    "impatient_discretionary": ImpatientDiscretionary,
    "cash_envelope": CashEnvelope,
    "line_appropriations": LineAppropriations,
    "late_release": LateRelease,
    "negotiating_cycle": NegotiatingCycle,
    "revised_order": RevisedOrder,
}

FINAL_BUYERS = {"reciprocal_grants": ReciprocalGrants, "outside_quote": OutsideQuote}
