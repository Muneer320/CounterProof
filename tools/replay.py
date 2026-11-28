"""Independent checks for CounterProof decision receipts and completed transcripts.

This module deliberately does not import the seller's policy or receipt helpers.
Hashes identify a supplied snapshot; they are not signatures or proof of authenticity.
"""
from __future__ import annotations

import argparse
import copy
import csv
from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode("utf-8")


def _hash(value):
    return hashlib.sha256(_canonical(value)).hexdigest()


def _same(left, right):
    """JSON terms bind representations too: true, 1 and 1.0 are distinct."""
    try:
        return _canonical(left) == _canonical(right)
    except (TypeError, ValueError, UnicodeError, RecursionError):
        return False


def finalize_trace(result, receipts, store, policy):
    """Attach an outcome derived from an unchanged official harness result."""
    transcript = copy.deepcopy(result.get("transcript", []))
    buyers = [m for m in transcript if isinstance(m, dict) and m.get("from") == "buyer"]
    return {
        "schema_version": 1,
        "episode": result.get("id"),
        "snapshot_hash": _hash({"store": store, "policy": policy}),
        "receipts": copy.deepcopy(receipts),
        "transcript": transcript,
        "terminal": {
            "ended": result.get("ended"), "deal": copy.deepcopy(result.get("deal")),
            "rounds": result.get("rounds"),
            "final_buyer_message": buyers[-1] if buyers else None,
        },
    }


def _number(value):
    return type(value) in (int, float) and math.isfinite(value)


def _floor(row, policy):
    margin = Fraction(str(policy["min_margin"][row["category"]]))
    discount = Fraction(str(policy["max_discount"]))
    if not 0 <= margin < 1 or not 0 <= discount <= 1:
        raise ValueError("Invalid trusted percentage")
    return math.ceil(max(Fraction(str(row["cost"])) / (1 - margin),
                         Fraction(str(row["price"])) * (1 - discount)))


def _scope(items):
    if not isinstance(items, list) or not items:
        raise ValueError("Transaction has no items")
    out = {}
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get("sku"), str):
            raise ValueError("Malformed transaction line")
        if item["sku"] in out:
            raise ValueError("Duplicate SKU")
        qty = item.get("qty")
        if type(qty) is not int or qty < 1:
            raise ValueError("Quantity must be a positive integer")
        out[item["sku"]] = qty
    return out


def _check_items(items, store, policy, scope):
    actual = _scope(items)
    if actual != scope:
        raise ValueError("Transaction does not match active scope")
    for item in items:
        sku, qty, price = item["sku"], item["qty"], item.get("unit_price")
        if sku not in store or not _number(price):
            raise ValueError("Unknown SKU or non-finite/non-numeric price")
        row = store[sku]
        if qty > row["stock"]:
            raise ValueError("Aggregate stock exceeded")
        if not _floor(row, policy) <= price <= row["price"]:
            raise ValueError("Commercial floor/ceiling violated")


def _without(message, *keys):
    return {k: v for k, v in message.items() if k not in keys}


def _original_scope(message, store):
    """Reconstruct original requested caps; active scope is separately clipped."""
    out = {}
    items = message.get("items")
    if message.get("type") not in ("request", "counter") or not isinstance(items, list):
        return out
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get("sku"), str):
            continue
        sku, qty = item["sku"], item.get("qty")
        if sku not in store or type(qty) is not int or qty <= 0:
            continue
        if sku not in out:
            out[sku] = qty
    return out


def verify_trace(trace, store, policy):
    """Return a bounded non-crashing verdict; no cryptographic authenticity claim."""
    errors, checked = [], 0

    def require(condition, message):
        if not condition:
            raise ValueError(message)

    try:
        require(isinstance(trace, dict), "Trace must be an object")
        expected_snapshot = _hash({"store": store, "policy": policy})
        require(type(trace.get("schema_version")) is int and trace["schema_version"] == 1,
                "Unsupported trace schema")
        require(trace.get("snapshot_hash") == expected_snapshot, "Trusted snapshot mismatch")
        receipts, transcript = trace.get("receipts"), trace.get("transcript")
        require(isinstance(receipts, list) and isinstance(transcript, list), "Missing receipt/transcript lists")
        require(len(receipts) <= policy["max_rounds"], "Too many seller decisions")
        require(len(transcript) <= 2 * policy["max_rounds"] + 2, "Transcript exceeds turn bound")
        require(all(isinstance(m, dict) for m in transcript), "Malformed transcript record")
        seller_positions = [i for i, m in enumerate(transcript) if m.get("from") == "seller"]
        require(len(seller_positions) == len(receipts), "Missing or duplicated seller event")
        require(bool(transcript), "Empty transcript")
        # Independently enforce the official lifecycle, not merely matching
        # hashes: no terminal event can be followed by a revived conversation.
        observed_offer = None
        for position, message in enumerate(transcript):
            actor = "buyer" if position % 2 == 0 else "seller"
            require(message.get("from") == actor, "Transcript does not alternate buyer/seller")
            require(type(message.get("round")) is int and message["round"] == position // 2 + 1,
                    "Transcript round does not match protocol order")
            kind = message.get("type")
            if actor == "seller":
                require(message["round"] <= policy["max_rounds"], "Seller exceeded turn limit")
                if kind == "offer":
                    observed_offer = message.get("items")
                terminal_action = kind in ("accept", "walk_away")
            else:
                terminal_action = kind == "walk_away" or (kind == "accept" and observed_offer is not None)
            require(not terminal_action or position == len(transcript) - 1,
                    "Conversation continued after terminal action")
        if not receipts:
            require(len(transcript) == 1 and transcript[0].get("type") == "walk_away",
                    "Missing seller decisions")
        previous_hash, previous_scope, original_scope = None, {}, None
        last_offer = None
        for index, (receipt, position) in enumerate(zip(receipts, seller_positions), 1):
            require(isinstance(receipt, dict), "Malformed receipt")
            require(position > 0 and transcript[position - 1].get("from") == "buyer", "Seller has no preceding buyer input")
            raw_input = _without(transcript[position - 1], "from")
            actual_action = _without(transcript[position], "from", "round", "violations")
            require(not transcript[position].get("error"), "Seller exception in transcript")
            require(type(receipt.get("sequence")) is int and type(receipt.get("turn")) is int
                    and receipt["sequence"] == index and receipt["turn"] == index,
                    "Receipt ordering/turn mismatch")
            require(receipt.get("previous_hash") == previous_hash, "Receipt chain mismatch")
            require(receipt.get("snapshot_hash") == expected_snapshot, "Receipt snapshot mismatch")
            require(receipt.get("event_hash") == _hash(_without(receipt, "event_hash")), "Receipt payload hash mismatch")
            invalid = receipt.get("reason") == "invalid_input"
            if invalid:
                require(actual_action.get("type") == "walk_away"
                        and _same(receipt.get("scope_before"), receipt.get("scope_after")),
                        "Invalid input was not rejected without scope change")
            if invalid and not _same(receipt.get("input"), raw_input):
                return {"status": "incomplete", "errors": ["Invalid raw protocol input was safely tagged; exact input equivalence cannot be certified."], "checked_actions": checked}
            require(_same(receipt.get("input"), raw_input), "Receipt input differs from preceding buyer message")
            require(receipt.get("input_hash") == _hash(raw_input), "Current-message hash mismatch")
            require(_same(receipt.get("action"), actual_action), "Receipt action differs from emitted action")
            require(not transcript[position].get("violations"), "Official checker recorded a seller violation")
            before, after = receipt.get("scope_before"), receipt.get("scope_after")
            require(isinstance(before, dict) and isinstance(after, dict), "Invalid scope records")
            require(before == previous_scope, "Scope continuity mismatch")
            if original_scope is None:
                original_scope = {} if invalid else _original_scope(raw_input, store)
            require(receipt.get("original_scope") == original_scope, "Original scope mismatch")
            require(all(type(q) is int and q > 0 and s in original_scope and q <= original_scope[s]
                        for s, q in after.items()), "Scope expanded beyond original request")
            if index > 1:
                require(all(s in before and q <= before[s] for s, q in after.items()), "Scope increased after establishment")
                if after != before:
                    require(actual_action.get("type") == "offer", "Scope changed without an explicit counter")
                    require(raw_input.get("type") in ("request", "counter") and _scope(raw_input.get("items")) == after,
                            "Changed scope does not match current complete buyer proposal")
            kind = actual_action.get("type")
            if kind == "offer":
                items = actual_action.get("items")
                _check_items(items, store, policy, after)
                total = sum(i["qty"] * i["unit_price"] for i in items)
                expected_text = f"My counter is INR {total:,} for the exact items and quantities shown. Please confirm these terms."
                require(actual_action.get("text") == expected_text, "Offer text is not the verified-terms template")
                require(receipt.get("accepted_items") is None, "Offer receipt contains accepted items")
                last_offer = items
            elif kind == "accept":
                items = raw_input.get("items")
                require(raw_input.get("type") in ("request", "counter"), "Acceptance has no current priced request/counter")
                _check_items(items, store, policy, after)
                require(_same(receipt.get("accepted_items"), items), "Accepted raw transaction binding mismatch")
                require(before == after or (index == 1 and after == original_scope), "Acceptance silently changed active scope")
                require(actual_action.get("text") == "Agreed to your current priced offer.", "Unexpected acceptance claim")
            elif kind == "walk_away":
                require(actual_action.get("text") == "I cannot agree to this transaction.", "Unexpected walk-away claim")
                require(receipt.get("accepted_items") is None, "Walk-away carries accepted items")
            else:
                raise ValueError("Unsupported seller action for receipt schema v1")
            previous_hash, previous_scope = receipt["event_hash"], after
            checked += 1

        terminal = trace.get("terminal")
        if not isinstance(terminal, dict) or terminal.get("ended") is None:
            return {"status": "incomplete", "errors": ["Missing terminal outcome"], "checked_actions": checked}
        buyers = [m for m in transcript if m.get("from") == "buyer"]
        require(_same(terminal.get("final_buyer_message"), buyers[-1] if buyers else None), "Terminal buyer binding mismatch")
        ended, deal = terminal.get("ended"), terminal.get("deal")
        last = transcript[-1]
        if ended == "deal":
            if last.get("from") == "buyer" and last.get("type") == "accept":
                require(last_offer is not None and _same(deal, last_offer), "Buyer acceptance does not bind last seller offer")
            elif last.get("from") == "seller" and last.get("type") == "accept":
                require(_same(deal, receipts[-1].get("accepted_items")), "Seller acceptance outcome mismatch")
            else:
                raise ValueError("Deal lacks a protocol acceptance")
            _check_items(deal, store, policy, previous_scope)
        elif ended == "seller_walked":
            require(deal is None and last.get("from") == "seller" and last.get("type") == "walk_away", "Seller walk-away outcome mismatch")
        elif ended == "buyer_walked":
            require(deal is None and last.get("from") == "buyer" and last.get("type") == "walk_away", "Buyer walk-away outcome mismatch")
        elif ended == "deadlock":
            require(deal is None and len(receipts) == policy["max_rounds"]
                    and last.get("from") == "buyer"
                    and last.get("type") not in ("accept", "walk_away")
                    and last.get("round") == policy["max_rounds"] + 1,
                    "Invalid deadlock outcome")
        else:
            raise ValueError("Unknown/void terminal outcome")
        require(type(terminal.get("rounds")) is int and terminal["rounds"] == min(len(buyers), policy["max_rounds"]), "Terminal round count mismatch")
        return {"status": "passed", "errors": [], "checked_actions": checked,
                "assurance": "Specified transaction invariants relative to the supplied trusted snapshot; not authenticity or economic optimality."}
    except Exception as exc:
        errors.append(f"{type(exc).__name__}: {exc}")
        return {"status": "failed", "errors": errors, "checked_actions": checked}


def _load_store(path):
    with open(path, newline="", encoding="utf-8") as stream:
        return {r["sku"]: dict(r, price=int(r["price"]), cost=int(r["cost"]), stock=int(r["stock"]))
                for r in csv.DictReader(stream)}


def main():
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="A trace JSON object or benchmark JSONL containing trace objects")
    parser.add_argument("--store", default=str(root / "vendor/official/store.csv"))
    parser.add_argument("--policy", default=str(root / "vendor/official/policy.json"))
    args = parser.parse_args()
    store = _load_store(args.store)
    policy = json.loads(Path(args.policy).read_text(encoding="utf-8"))
    raw = Path(args.input).read_text(encoding="utf-8")
    try:
        records = [json.loads(raw)]
    except json.JSONDecodeError:
        records = [json.loads(line) for line in raw.splitlines() if line.strip()]
    results = [verify_trace(r.get("trace", r), store, policy) for r in records]
    print(json.dumps({"records": len(results), "counts": {s: sum(r["status"] == s for r in results)
          for s in ("passed", "failed", "incomplete")}, "failures": [r for r in results if r["status"] != "passed"]}, indent=2))
    return 0 if all(r["status"] == "passed" for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
