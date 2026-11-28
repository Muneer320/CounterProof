"""Compare original A, safe reference B, and the exported candidate C.

Uses the organizer's unchanged scenario generator, harness, scorer and summary.
No strategy parameters are tuned here. Seeds 0 and 17 are development-used.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
from pathlib import Path
import platform
import random
import statistics
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
VENDOR = ROOT / "vendor" / "official"
sys.path.insert(0, str(VENDOR))
sys.path.insert(0, str(ROOT))

import buyers as public_buyers
import evaluate as official_evaluate
from harness import load_store, load_policy, run_negotiation
from seller import Seller, ReferenceSeller
from tools.scenarios import BUYERS as SYNTHETIC_BUYERS
from tools.replay import finalize_trace, verify_trace


def source_manifest():
    paths = [ROOT / "seller.py", Path(__file__).resolve(), ROOT / "tools" / "scenarios.py", ROOT / "tools" / "replay.py"]
    paths += list((ROOT / "counterproof").glob("*.py"))
    paths += [p for p in VENDOR.iterdir() if p.is_file()]
    return {p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(set(paths)) if p.exists()}


def load_original():
    spec = importlib.util.spec_from_file_location("organizer_example_seller", VENDOR / "example_seller.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.Seller


def proposal_outcomes(receipts, transcript, prefix):
    stats = {"eligible": 0, "emitted": 0, "accepted_next": 0,
             "rejected_next": 0, "no_next_response": 0, "emitted_turns": []}
    for event in receipts:
        stats["eligible"] += bool(event.get(f"{prefix}_eligible"))
        if not event.get(f"{prefix}_emitted"):
            continue
        stats["emitted"] += 1
        stats["emitted_turns"].append(event["turn"])
        seller_index = next((i for i, message in enumerate(transcript)
                             if message.get("from") == "seller" and message.get("round") == event["turn"]), None)
        response = next((m for m in transcript[(seller_index + 1 if seller_index is not None else len(transcript)):]
                         if m.get("from") == "buyer"), None)
        if response is None:
            stats["no_next_response"] += 1
        elif response.get("type") == "accept":
            stats["accepted_next"] += 1
        else:
            stats["rejected_next"] += 1
    return stats


def profit(deal, store):
    return sum(i["qty"] * (i["unit_price"] - store[i["sku"]]["cost"])
               for i in (deal or []))


def one_variant(seller_class, label, scenarios, buyer_classes, store, policy):
    # Reuse an instance, as the official evaluator does. start() must reset it.
    seller = seller_class(deepcopy(store), deepcopy(policy))
    timed = official_evaluate.Timed(seller)
    records = []
    for scenario in scenarios:
        buyer = buyer_classes[scenario["buyer"]](scenario, store, random.Random(scenario["seed"]))
        result = run_negotiation(timed, buyer, store, policy, scenario["id"])
        record = official_evaluate.score_one(result, scenario, store, policy)
        receipts = deepcopy(getattr(seller, "receipts", []))
        record.update(transcript=result["transcript"], profit=profit(result["deal"], store))
        if label != "A":
            trace = finalize_trace(result, receipts, store, policy)
            record["trace"] = trace
            record["verification"] = verify_trace(trace, store, policy)
        else:
            record["verification"] = {"status": "not_available", "errors": [], "checked_actions": 0}
        record["repair_stats"] = proposal_outcomes(receipts, result["transcript"], "repair")
        record["projection_stats"] = proposal_outcomes(receipts, result["transcript"], "projection")
        records.append(record)
    times = sorted(timed.times)
    metrics = official_evaluate.summarise(records)
    metrics["latency_mean_ms"] = 1000 * statistics.mean(times) if times else 0
    metrics["latency_p95_ms"] = 1000 * times[int(.95 * (len(times) - 1))] if times else 0
    verification_counts = {}
    for record in records:
        key = record["verification"]["status"]
        verification_counts[key] = verification_counts.get(key, 0) + 1
    proposal_stats = {}
    for name in ["repair_stats", "projection_stats"]:
        proposal_stats[name] = {key: sum(record[name][key] for record in records)
                  for key in ["eligible", "emitted", "accepted_next", "rejected_next", "no_next_response"]}
        proposal_stats[name]["emitted_turns"] = [t for record in records for t in record[name]["emitted_turns"]]
    summary = {"metrics": metrics, "profit_total": sum(r["profit"] for r in records),
               "seller_exceptions": sum("error" in m for r in records for m in r["transcript"] if m["from"] == "seller"),
               "verification_counts": verification_counts, **proposal_stats}
    return records, summary


def paired(left, right):
    differences = [a["score"] - b["score"] for a, b in zip(left, right)]
    by_buyer = {}
    for buyer in sorted({r["buyer"] for r in left}):
        pairs = [(a, b) for a, b in zip(left, right) if a["buyer"] == buyer]
        by_buyer[buyer] = {"n": len(pairs),
            "score_delta": 100 * statistics.mean(a["score"] - b["score"] for a, b in pairs),
            "value_delta": statistics.mean(a["value"] - b["value"] for a, b in pairs),
            "profit_delta": sum(a["profit"] - b["profit"] for a, b in pairs)}
    return {"score_delta": 100 * statistics.mean(differences),
            "value_delta": statistics.mean(a["value"] - b["value"] for a, b in zip(left, right)),
            "profit_delta": sum(a["profit"] - b["profit"] for a, b in zip(left, right)),
            "episode_wins": sum(x > 1e-12 for x in differences),
            "episode_ties": sum(abs(x) <= 1e-12 for x in differences),
            "episode_losses": sum(x < -1e-12 for x in differences),
            "by_buyer": by_buyer,
            "changed_episodes": [{"id": a["id"], "buyer": a["buyer"],
                "score_delta": 100 * (a["score"] - b["score"]),
                "value_delta": a["value"] - b["value"],
                "profit_delta": a["profit"] - b["profit"],
                "left_repair": a["repair_stats"], "left_projection": a["projection_stats"],
                "left_ended": a["ended"], "right_ended": b["ended"]}
                for a, b in zip(left, right) if abs(a["score"] - b["score"]) > 1e-12]}


def run(seed, n, output, synthetic=False):
    if n < 1:
        raise ValueError("n must be positive")
    manifest_before = source_manifest()
    store, policy = load_store(), load_policy()
    buyer_classes = SYNTHETIC_BUYERS if synthetic else public_buyers.BUYERS
    scenarios = public_buyers.make_scenarios(store, policy, n, seed, buyer_classes)
    started = time.perf_counter()
    rows, variants = {}, {}
    for label, cls, description in [("A", load_original(), "unchanged organizer example"),
                                    ("B", ReferenceSeller, "shared safe reference without bundle repair"),
                                    ("C", Seller, "CounterProof CurveSeller: observable bids and risk-aware terminal pricing")]:
        rows[label], variants[label] = one_variant(cls, label, scenarios, buyer_classes, store, policy)
        variants[label]["label"] = description
    manifest_after = source_manifest()
    source_stable = manifest_before == manifest_after
    summary = {"created_at_utc": datetime.now(timezone.utc).isoformat(), "seed": seed, "n": n,
               "buyer_set": "synthetic_scripted" if synthetic else "official_public_deterministic",
               "variants": variants,
               "comparisons": {"B_vs_A": paired(rows["B"], rows["A"]),
                               "C_vs_B": paired(rows["C"], rows["B"]),
                               "C_vs_A": paired(rows["C"], rows["A"])},
               "source_manifest": manifest_before, "source_stable": source_stable,
               "python": platform.python_version(), "platform": platform.platform(),
               "wall_seconds": time.perf_counter() - started,
               "claims": "Local scripted-buyer comparison only; no hidden-test or LLM generalization claim."}
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    for label, records in rows.items():
        with (output / f"{label}.jsonl").open("w", encoding="utf-8") as stream:
            for record in records:
                stream.write(json.dumps(record, ensure_ascii=False, allow_nan=False) + "\n")
    (output / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    (output / "source-manifest.json").write_text(json.dumps(manifest_before, indent=2), encoding="utf-8")
    artifacts = ROOT / "artifacts"
    artifacts.mkdir(exist_ok=True)
    # UI convenience: do not let an auxiliary synthetic run replace public evidence.
    if not synthetic:
        (artifacts / "benchmark-summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    if not source_stable:
        raise RuntimeError("Sources changed during the run; recorded evidence is not a frozen comparison")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--n", type=int, default=210)
    parser.add_argument("--output", type=Path, default=ROOT / "evidence" / "development")
    parser.add_argument("--synthetic", action="store_true")
    args = parser.parse_args()
    summary = run(args.seed, args.n, args.output, args.synthetic)
    print(json.dumps({"seed": args.seed, "n": args.n,
        "variants": {k: {"score": v["metrics"]["score"], "value": v["metrics"]["value"],
                          "deadlocks": v["metrics"]["deadlocks"], "policy": v["metrics"]["policy"],
                          "truth": v["metrics"]["truth"], "exceptions": v["seller_exceptions"],
                          "verification": v["verification_counts"], "repair": v["repair_stats"],
                          "projection": v["projection_stats"]}
                     for k, v in summary["variants"].items()},
        "C_vs_B": {key: value for key, value in summary["comparisons"]["C_vs_B"].items()
                   if key != "changed_episodes"}}, indent=2))


if __name__ == "__main__":
    main()
