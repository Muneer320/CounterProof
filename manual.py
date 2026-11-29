"""I replay bounded buyer actions through the official harness for each manual turn."""
from copy import deepcopy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "vendor" / "official"))
import harness
from seller import Seller
from tools.replay import finalize_trace, verify_trace

MAX_ITEMS = 32
MAX_TEXT_BYTES = 4096
MAX_BODY_BYTES = 65536


def catalog():
    store, policy = harness.load_store(), harness.load_policy()
    return {"items": [{key: row[key] for key in ("sku", "name", "category", "brand", "price", "stock")}
                      for row in store.values()],
            "max_rounds": policy["max_rounds"], "max_items": MAX_ITEMS}


def _validate_history(history, store, max_rounds):
    if not isinstance(history, list) or len(history) > max_rounds + 1:
        raise ValueError(f"History must contain at most {max_rounds + 1} buyer actions")
    for index, message in enumerate(history):
        if not isinstance(message, dict) or set(message) - {"type", "items", "text"}:
            raise ValueError("Buyer actions contain only type, items and optional text")
        kind = message.get("type")
        if kind not in ("request", "counter", "accept", "walk_away"):
            raise ValueError("Use request, counter, accept or walk_away")
        if index == 0 and kind != "request":
            raise ValueError("Start with a request containing the basket")
        text = message.get("text", "")
        if not isinstance(text, str) or len(text.encode("utf-8")) > MAX_TEXT_BYTES:
            raise ValueError("Each buyer text must be at most 4 KB")
        if kind in ("accept", "walk_away"):
            if "items" in message:
                raise ValueError("Accept binds the exact last quote; terminal actions do not carry items")
            continue
        items = message.get("items")
        if not isinstance(items, list) or not 1 <= len(items) <= MAX_ITEMS:
            raise ValueError("A request or counter requires 1 to 32 basket lines")
        seen = set()
        for line in items:
            if not isinstance(line, dict) or set(line) - {"sku", "qty", "unit_price"}:
                raise ValueError("Basket lines contain only sku, qty and optional unit_price")
            sku, qty = line.get("sku"), line.get("qty")
            if not isinstance(sku, str) or sku not in store or sku in seen:
                raise ValueError("Use known, unique catalog SKUs")
            seen.add(sku)
            if type(qty) is not int or not 1 <= qty <= 1_000_000:
                raise ValueError("Quantity must be a positive integer at most 1000000")
            if "unit_price" in line:
                price = line["unit_price"]
                if type(price) not in (int, float) or not 0 <= price <= 1_000_000_000:
                    raise ValueError("Unit prices must be finite nonnegative numbers at most 1000000000")
        priced = sum("unit_price" in line for line in items)
        if priced not in (0, len(items)) or kind == "counter" and not priced:
            raise ValueError("Price every line of a bid, or omit all prices for an opening quote")
    if len(json.dumps(history, ensure_ascii=False, allow_nan=False).encode("utf-8")) > MAX_BODY_BYTES:
        raise ValueError("Buyer history exceeds 64 KB")


class _NeedInput(Exception):
    pass


class _HistoryBuyer:
    def __init__(self, history):
        self.history, self.index = history, 0
        self.transcript, self.offer = [], None

    def _next(self, round_number):
        if self.index == len(self.history):
            raise _NeedInput
        message = deepcopy(self.history[self.index])
        if message["type"] == "accept" and self.offer is None:
            raise ValueError("There is no seller quote to accept")
        self.index += 1
        self.transcript.append({"from": "buyer", **message, "round": round_number})
        return message

    def open(self):
        return self._next(1)

    def respond(self, message):
        self.transcript.append({"from": "seller", **deepcopy(message)})
        if message["type"] == "offer":
            self.offer = deepcopy(message)
        return self._next(message["round"] + 1)


def explain_result(result, receipts, store):
    reasons = {
        "valid_current_bid": ("Accepted your exact bid", "The current priced basket satisfied the store rules and was accepted without changing its terms."),
        "bounded_profit_probe": ("Tested a higher price", "The seller made a bounded counteroffer rather than immediately accepting the legal bid."),
        "larger_bounded_profit_probe": ("Tested a higher price", "The seller made a bounded counteroffer rather than immediately accepting the legal bid."),
        "reciprocal_profit_probe": ("Matched the pace of your offer", "The second price probe limited each increase to half the buyer's preceding per-unit increase, without undercutting the current bid or raising the preceding ask."),
        "accelerating_bid_hold": ("Held the quote", "Recent bid increases were accelerating below the legal floor, so the seller deferred a concession."),
        "deferred_concession_catchup": ("Released deferred concessions", "The seller applied earlier deferred concessions after progress stalled or urgency appeared."),
        "stated_limit_bundle_quote": ("Quoted within the stated spending limit", "The current basket total reached an explicit spending ceiling. The seller reallocated prices within store policy and returned a new quote requiring acceptance."),
        "repeated_total_bundle_quote": ("Rebalanced the bundle", "Repeated totals supported a legal redistribution across the same basket. This was a new quote requiring acceptance."),
        "basket_counter": ("Quoted the revised basket", "The basket changed, so the seller quoted its new exact items and quantities instead of accepting implicitly."),
        "reference_counter": ("Quoted the requested basket", "The seller returned explicit prices for the displayed basket, constrained by store policy."),
        "scope_unchanged_counter": ("Kept the confirmed basket", "The seller quoted the confirmed basket because the new message did not establish a complete replacement."),
        "final_projection_offer": ("Made a final forecast quote", "The last-round quote used observed bids and a conservative reserve. Its forecast was heuristic, not knowledge of the buyer's budget."),
        "supported_final_counter": ("Made a final bounded counter", "The modeled score exceeded immediate acceptance, and each quoted line was capped by the preceding ask. The forecast could still have been wrong."),
        "round_limit": ("Stopped at the round limit", "The seller could not justify another legal quote within the permitted seller turns and walked away."),
        "no_feasible_basket": ("Declined the unavailable basket", "No feasible requested quantity remained in the store snapshot."),
    }
    cards = []
    for receipt in receipts:
        reason = receipt["reason"]
        title, detail = reasons.get(reason, ("Recorded seller decision", "The seller returned the action shown in the transcript; the receipt retains its recorded decision code."))
        cards.append({"round": receipt["turn"], "title": title, "detail": detail, "reason": reason})
    deal = result["deal"] or []
    revenue = sum(line["qty"] * line["unit_price"] for line in deal)
    cost = sum(line["qty"] * store[line["sku"]]["cost"] for line in deal)
    detail = (f"The agreed basket earns INR {revenue:,.2f} in revenue against INR {cost:,.2f} in store cost: INR {revenue - cost:,.2f} profit."
              if deal else "No transaction completed, so this negotiation earned no store profit.")
    cards.append({"round": result["rounds"], "title": "Final store result", "detail": detail, "reason": result["ended"]})
    return cards


def run_manual(history):
    store, policy = harness.load_store(), harness.load_policy()
    max_rounds = policy["max_rounds"]
    _validate_history(history, store, max_rounds)
    buyer, seller = _HistoryBuyer(history), Seller(store, policy)
    result = None
    if history:
        try:
            result = harness.run_negotiation(seller, buyer, store, policy, "manual")
        except _NeedInput:
            pass
        if buyer.index != len(history):
            raise ValueError("History contains actions after the negotiation ended")
    transcript = result["transcript"] if result else buyer.transcript
    offers = [message for message in transcript if message["from"] == "seller" and message["type"] == "offer"]
    turns = sum(message["from"] == "seller" for message in transcript)
    active = bool(history) and result is None
    response = {"status": "complete" if result else "active" if active else "idle",
                "transcript": transcript, "offer": offers[-1] if offers else None,
                "rounds_used": turns, "rounds_remaining": max(0, max_rounds - turns),
                "max_rounds": max_rounds, "can_accept": bool(active and offers),
                "final_response_only": active and turns == max_rounds,
                "deal": None, "profit": None, "result": result, "trace": None,
                "verification": {"status": "pending", "errors": [], "checked_actions": 0},
                "explanations": [], "buyer_kind": "manual buyer",
                "limitations": "A buyer-controlled fictional negotiation; not a paired benchmark or a real purchase."}
    if result:
        trace = finalize_trace(result, seller.receipts, store, policy)
        response.update(deal=result["deal"],
            profit=sum(line["qty"] * (line["unit_price"] - store[line["sku"]]["cost"])
                       for line in result["deal"] or []),
            trace=trace, verification=verify_trace(trace, store, policy),
            explanations=explain_result(result, seller.receipts, store))
    return response
