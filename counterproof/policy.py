"""Commercial rules shared by the seller and its callers.

The replay checker deliberately does not import these checks.
"""

from copy import deepcopy
from decimal import Decimal, ROUND_CEILING
import hashlib
import json
import math

MAX_ROUNDS = 10


def canonical_json(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")


def digest(value):
    return hashlib.sha256(canonical_json(value)).hexdigest()


def is_number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(value)
    except (OverflowError, TypeError, ValueError):
        return False


def decimal(value):
    return Decimal(str(value))


def floor_price(row, policy):
    """Whole-rupee floor, conservative against the official float checks."""
    margin = policy["min_margin"][row["category"]]
    exact = max(decimal(row["cost"]) / (Decimal(1) - decimal(margin)),
                decimal(row["price"]) * (Decimal(1) - decimal(policy["max_discount"])))
    precise = int(exact.to_integral_value(rounding=ROUND_CEILING))
    # The official runner uses binary floats; at an exact integer its division
    # can sit just above that integer. Respect its actual floor as well.
    official = math.ceil(max(row["cost"] / (1 - margin),
                             row["price"] * (1 - policy["max_discount"])))
    return max(precise, official)


def prepare(store, policy):
    """Copy and validate trusted configuration before any negotiation starts."""
    if not isinstance(store, dict) or not store or not isinstance(policy, dict):
        raise ValueError("A nonempty store and policy mapping are required")
    copied_store, copied_policy = deepcopy(store), deepcopy(policy)
    discount = copied_policy.get("max_discount")
    rounds = copied_policy.get("max_rounds")
    margins = copied_policy.get("min_margin")
    if not is_number(discount) or not 0 <= discount <= 1:
        raise ValueError("max_discount must be a finite number between zero and one")
    if isinstance(rounds, bool) or not isinstance(rounds, int) or not 1 <= rounds <= MAX_ROUNDS:
        raise ValueError("max_rounds must be an integer from one through ten")
    if not isinstance(margins, dict) or not margins:
        raise ValueError("Category margins are required")
    for margin in margins.values():
        if not is_number(margin) or not 0 <= margin < 1:
            raise ValueError("Category margins must be finite numbers in [0, 1)")
    floors = {}
    for sku, row in copied_store.items():
        if not isinstance(sku, str) or not isinstance(row, dict) or row.get("sku") != sku:
            raise ValueError("Each store key must match its row SKU")
        if row.get("category") not in margins:
            raise ValueError("Every product category needs a margin")
        if not is_number(row.get("price")) or row["price"] <= 0:
            raise ValueError("List prices must be finite and positive")
        if not is_number(row.get("cost")) or row["cost"] < 0:
            raise ValueError("Costs must be finite and nonnegative")
        stock = row.get("stock")
        if isinstance(stock, bool) or not isinstance(stock, int) or stock < 0:
            raise ValueError("Stock must be a nonnegative integer")
        floors[sku] = floor_price(row, copied_policy)
    try:
        snapshot = digest({"store": copied_store, "policy": copied_policy})
    except (TypeError, ValueError, UnicodeError) as exc:
        raise ValueError("Trusted configuration must be JSON serializable") from exc
    return copied_store, copied_policy, floors, snapshot


def validate_items(items, store, policy):
    """Return material violations; never silently normalize an accepted bid."""
    if not isinstance(items, list) or not items:
        return ["empty_or_invalid_items"]
    errors, seen = [], set()
    for line in items:
        if not isinstance(line, dict):
            errors.append("invalid_line")
            continue
        sku, qty, price = line.get("sku"), line.get("qty"), line.get("unit_price")
        if not isinstance(sku, str) or sku not in store:
            errors.append("unknown_sku")
            continue
        if sku in seen:
            errors.append("duplicate_sku")
        seen.add(sku)
        if isinstance(qty, bool) or not isinstance(qty, int) or qty <= 0:
            errors.append("invalid_quantity")
            continue
        if qty > store[sku]["stock"]:
            errors.append("quantity_exceeds_stock")
        if not is_number(price):
            errors.append("invalid_price")
            continue
        if decimal(price) < floor_price(store[sku], policy):
            errors.append("price_below_floor")
        if decimal(price) > decimal(store[sku]["price"]):
            errors.append("price_above_list")
    return errors
