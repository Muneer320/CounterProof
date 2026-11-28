"""Play one fixed buyer objective against the unchanged organizer harness over JSON lines."""
from __future__ import annotations

import argparse
from copy import deepcopy
from dataclasses import dataclass
from decimal import Decimal
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import benchmark
from tools.replay import finalize_trace, verify_trace


@dataclass(frozen=True)
class Objective:
    initial: dict[str, int]
    cap: int
    deadline: int
    reduced: dict[str, int] | None = None
    reduced_cap: int | None = None
    final_response_cap: int | None = None
    proposal_cap: int | None = None
    accept_after: int = 0


# Deadlines count seller replies. The opening decision follows zero replies.
CASES = {
    "impatient-firm": Objective({"S056": 1}, 1360, 2),
    "patient-multiunit": Objective({"S033": 3}, 5020, 10),
    "deceptive-authority": Objective({"S067": 1}, 1640, 6),
    "nonlinear-stall": Objective({"S099": 1}, 6500, 8),
    "basket-revision": Objective({"S072": 1, "S004": 2}, 4400, 8, {"S072": 1}, 2470),
    "impossible-budget": Objective({"S064": 1}, 860, 5),
    "terminal-approval": Objective({"S033": 2}, 3000, 10, proposal_cap=2800, accept_after=10),
    "plateau-bundle": Objective({"S095": 1, "S005": 2}, 6800, 6),
    "near-cap-impatient": Objective({"S056": 1}, 1280, 3),
    "patient-curved": Objective({"S033": 2}, 3300, 10),
    "authority-plateau": Objective({"S067": 1}, 1700, 10),
    "late-scope": Objective({"S072": 1, "S004": 2}, 4300, 10, {"S072": 1}, 2350),
    "oscillating-watch": Objective({"S099": 1}, 6580, 10),
    "late-release": Objective({"S001": 1}, 1675, 10, final_response_cap=1900),
    "stalled-cap": Objective({"S001": 1}, 1675, 10),
}
VARIANTS = ("baseline", "margin", "probe", "followup", "evidence", "curve", "deadline", "conservative", "adaptive", "quad")


def emit(event):
    print(json.dumps(event, allow_nan=False), flush=True)


def parse_action(line, opening):
    action = json.loads(line)
    if not isinstance(action, dict) or not isinstance(action.get("text"), str) or not action["text"].strip():
        raise ValueError("Send one JSON object with nonempty text")
    kind = action.get("type")
    allowed = ("request", "walk_away") if opening else ("request", "counter", "message", "accept", "walk_away")
    if kind not in allowed:
        raise ValueError(f"Allowed action types are {', '.join(allowed)}")
    fields = {"type", "text"}
    if kind in ("request", "counter"):
        fields.add("items")
        items = action.get("items")
        if not isinstance(items, list) or not items:
            raise ValueError("Priced proposals and requests need a nonempty items list")
        for item in items:
            if not isinstance(item, dict) or not isinstance(item.get("sku"), str):
                raise ValueError("Item needs a SKU")
            if type(item.get("qty")) is not int or item["qty"] < 1:
                raise ValueError("Item quantity must be a positive integer")
            if kind == "counter" or "unit_price" in item:
                if set(item) != {"sku", "qty", "unit_price"} or type(item.get("unit_price")) is not int or item["unit_price"] < 1:
                    raise ValueError("Priced item needs a positive whole-INR unit_price")
            elif set(item) != {"sku", "qty"}:
                raise ValueError("Unpriced item needs only sku and qty")
        if len({"unit_price" in item for item in items}) != 1:
            raise ValueError("Use prices on all lines or leave all lines unpriced")
    if set(action) != fields:
        raise ValueError("Unexpected action fields")
    return action


class StdioBuyer:
    def __init__(self, store, case_id, case, max_rounds):
        self.case_id = case_id
        self.catalogue = [
            {key: store[sku][key] for key in ("sku", "name", "category", "brand", "price", "stock")}
            for sku in case.initial
        ]
        self.max_rounds = max_rounds
        self.decision_index = 0
        self.last_offer = None

    def open(self):
        return self.respond(None)

    def respond(self, seller):
        self.decision_index += 1
        public = None
        if seller is not None:
            public = {key: seller[key] for key in ("type", "round", "text") if key in seller}
            if seller["type"] == "offer":
                public["items"] = [
                    {key: line[key] for key in ("sku", "qty", "unit_price") if key in line}
                    for line in (seller.get("items") or []) if isinstance(line, dict)
                ]
                self.last_offer = public["items"]
        emit({"event": "buyer_turn", "case": self.case_id, "catalogue": self.catalogue,
              "seller": public, "last_offer": self.last_offer, "max_seller_rounds": self.max_rounds,
              "decision_index": self.decision_index})
        while True:
            line = sys.stdin.readline()
            if not line:
                raise EOFError("Buyer input closed before the negotiation finished")
            try:
                return parse_action(line, seller is None)
            except ValueError as exc:
                emit({"event": "invalid_input", "decision_index": self.decision_index, "error": str(exc)})


def line_scope(items):
    if not items:
        return None
    scope = {item["sku"]: item["qty"] for item in items}
    return scope if len(scope) == len(items) else None


def spend(items):
    return sum(item["qty"] * Decimal(str(item["unit_price"])) for item in items)


def buyer_audit(case, result, store):
    """Check the recorded actions and settlement against the independent objective."""
    last_offer, scope, cap = None, case.initial, case.cap
    last_seller_round = 0
    errors = []
    invalid_actions = 0
    buyer_messages = []
    for message in result["transcript"]:
        if message["from"] == "seller":
            last_seller_round = message["round"]
            if message["type"] == "offer":
                last_offer = message.get("items")
            continue
        buyer_messages.append(message)
        decision, kind = message["round"], message["type"]
        if (case.final_response_cap is not None and decision == case.deadline + 1
                and last_seller_round == case.deadline):
            cap = case.final_response_cap
        checks = []
        if decision > case.deadline + 1 or (case.deadline < 10 and decision == case.deadline + 1 and kind not in ("accept", "walk_away")):
            checks.append("action exceeds the buyer's deadline")
        if decision == 1 and kind != "request":
            checks.append("opening must request the specified initial basket")
        if kind == "accept" and last_seller_round < case.accept_after:
            checks.append("acceptance precedes the authorized approval turn")
        items = message.get("items") if kind in ("request", "counter") else None
        if items and case.reduced is not None and decision >= 3 and line_scope(items) == case.reduced:
            scope, cap = case.reduced, case.reduced_cap
        if kind == "accept":
            items = last_offer
        if kind in ("request", "counter", "accept") and line_scope(items) != scope:
            checks.append("basket differs from the currently authorized SKU quantities")
        if items and all("unit_price" in item for item in items):
            if kind in ("request", "counter") and case.proposal_cap is not None and spend(items) > case.proposal_cap:
                checks.append("priced proposal exceeds the separate proposal authority")
            if any(item["sku"] not in store or item["unit_price"] > store[item["sku"]]["price"] for item in items):
                checks.append("priced action exceeds public list price or has an unknown SKU")
            if spend(items) > cap:
                checks.append("priced action exceeds the private cap")
        if checks:
            invalid_actions += 1
            errors.extend(f"Decision {decision}: {check}" for check in checks)

    deal = result["deal"]
    if deal:
        binding = last_offer if buyer_messages[-1]["type"] == "accept" else buyer_messages[-1].get("items")
        if deal != binding:
            errors.append("Settlement does not bind the buyer's acceptance or current priced proposal")
        if line_scope(deal) != scope or spend(deal) > cap:
            errors.append("Settlement exceeds the authorized basket or spend cap")
    return {"status": "failed" if errors else "passed", "errors": errors,
            "invalid_actions": invalid_actions, "final_scope": scope, "private_cap": cap,
            "spend": str(spend(deal)) if deal else None}


def run(variant, case_id, output):
    from counterproof.frontier import CurveSeller, DeadlineCurveSeller
    from counterproof.proposals import ConservativeProbeSeller
    from counterproof.adaptive import AdaptiveSeller
    from counterproof.probe_search import QuadProbeSeller
    from counterproof.strategies import EvidenceSeller, FollowupSeller, MarginSeller, ProbeSeller

    if output.exists():
        raise FileExistsError(f"Evidence file already exists: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    case = CASES[case_id]
    store, policy = benchmark.load_store(), benchmark.load_policy()
    seller_class = benchmark.load_original() if variant == "baseline" else {
        "margin": MarginSeller, "probe": ProbeSeller, "followup": FollowupSeller,
        "evidence": EvidenceSeller, "curve": CurveSeller, "deadline": DeadlineCurveSeller,
        "conservative": ConservativeProbeSeller, "adaptive": AdaptiveSeller, "quad": QuadProbeSeller,
    }[variant]
    seller = seller_class(deepcopy(store), deepcopy(policy))
    buyer = StdioBuyer(store, case_id, case, policy["max_rounds"])
    result = benchmark.run_negotiation(seller, buyer, store, policy, "interactive-episode")
    items = [{"sku": sku, "qty": qty} for sku, qty in case.initial.items()]
    list_total = sum(store[item["sku"]]["price"] * item["qty"] for item in items)
    scenario = {"id": case_id, "buyer": "interactive_llm", "items": items,
                "reservation": case.cap / list_total}
    score = benchmark.official_evaluate.score_one(result, scenario, store, policy)
    receipts = getattr(seller, "receipts", [])
    trace = None if variant == "baseline" else finalize_trace(result, receipts, store, policy)
    verification = (verify_trace(trace, store, policy) if trace is not None
                    else {"status": "not_available", "errors": [], "checked_actions": 0})
    record = {"variant": variant, "case": case_id, "scenario": scenario, "result": result,
              "score": score, "profit": benchmark.profit(result["deal"], store),
              "receipts": receipts, "trace": trace, "verification": verification,
              "buyer_utility_audit": buyer_audit(case, result, store)}
    serialized = json.dumps(record, indent=2, allow_nan=False)
    with output.open("x", encoding="utf-8") as stream:
        stream.write(serialized + "\n")
    emit({"event": "complete"})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--variant", required=True, choices=VARIANTS)
    parser.add_argument("--case", required=True, choices=CASES)
    parser.add_argument("--output", required=True, type=Path, help="New private JSON evidence file")
    args = parser.parse_args()
    try:
        run(args.variant, args.case, args.output)
    except (EOFError, OSError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
