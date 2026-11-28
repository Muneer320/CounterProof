"""Compare frozen pricing policies on paired official and separate diagnostic panels."""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import platform
import random
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import benchmark, economic_buyers, generalization_buyers


CHOICES = {"margin": "D1", "probe": "D2", "followup": "D3", "evidence": "D4"}
FINAL_PUBLIC = (29, 43, 71, 101, 167)


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2) + "\n", encoding="utf-8")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def manifest():
    files = {ROOT / "seller.py", ROOT / "app.py", ROOT / "docs/09-PROFIT-AND-COVERAGE-PLAN.md"}
    for directory in ("counterproof", "tools", "tests", "vendor", "prompts", "web"):
        files.update(p for p in (ROOT / directory).rglob("*")
                     if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc")
    files.update(p for p in (ROOT / "docs").rglob("*")
                 if p.is_file() and "prompt" in p.relative_to(ROOT).as_posix().lower())
    return {p.relative_to(ROOT).as_posix(): sha(p.read_bytes()) for p in sorted(files)}


def configurations(final):
    public = benchmark.public_buyers
    for seed in FINAL_PUBLIC if final else (0, 17):
        yield "public", seed, 210, public.BUYERS, public.make_scenarios
    yield ("economic", 211 if final else 0, 80 if final else 120,
           economic_buyers.FINAL_BUYERS if final else economic_buyers.BUYERS, public.make_scenarios)
    yield ("generalization", 307 if final else 0, 80 if final else 120,
           generalization_buyers.FINAL_BUYERS if final else generalization_buyers.BUYERS,
           generalization_buyers.make_scenarios)


def private_audit(name, buyer_cls, scenario, store, record):
    """Replay the buyer using its own authorization rules outside the negotiation."""
    if name == "public":
        return {"status": "not_assessed", "invalid_actions": None, "errors": []}
    buyer = buyer_cls(deepcopy(scenario), store, random.Random(scenario["seed"]))
    errors, invalid, previous, decision_round = [], 0, None, 0

    def permits(items):
        if name == "generalization":
            return buyer.acceptable(items)
        return buyer.usable(items) is not None and buyer.acceptable(items, decision_round)

    try:
        for msg in record["transcript"]:
            if msg["from"] == "seller":
                previous = {k: v for k, v in msg.items() if k not in ("from", "violations")}
                continue
            decision_round = previous["round"] if previous else 0
            actual = {k: v for k, v in msg.items() if k not in ("from", "round")}
            replayed = buyer.respond(deepcopy(previous)) if previous else buyer.open()
            if replayed != actual:
                errors.append(f"Buyer replay mismatch at decision {decision_round}")
            binding = actual.get("items") if actual["type"] in ("request", "counter") else None
            if actual["type"] == "accept":
                binding = (previous or {}).get("items")
            if actual["type"] in ("request", "counter", "accept") and not permits(binding):
                invalid += 1
                errors.append(f"Buyer issued an unaffordable or out-of-scope {actual['type']} at {decision_round}")
        if name == "generalization":
            settlement = generalization_buyers.validate_outcome(buyer, record)
            errors.extend(settlement["errors"])
        else:
            deal = record["deal"]
            if deal and not permits(deal):
                errors.append("Settlement exceeds current buyer authorization")
            settlement = {"spend": buyer.total(deal) if deal else None,
                          "private_budget": buyer.wallet}
    except Exception as exc:
        errors.append(f"Buyer replay failed: {type(exc).__name__}: {exc}")
        settlement = {}
    return {"status": "failed" if errors else "passed", "invalid_actions": invalid,
            "errors": errors, "settlement": settlement}


def percent(gain, baseline):
    return 100 * gain / baseline if baseline else None


def compare(candidate, baseline):
    identity = lambda r: (r["id"], r["buyer"])
    if list(map(identity, candidate)) != list(map(identity, baseline)):
        raise ValueError("Scenario identities differ between variants")
    diff = benchmark.paired(candidate, baseline)
    diff["profit_pct"] = percent(diff["profit_delta"], sum(r["profit"] for r in baseline))
    for name, family in diff["by_buyer"].items():
        family["profit_pct"] = percent(family["profit_delta"],
                                       sum(r["profit"] for r in baseline if r["buyer"] == name))
    return diff


def run_panel(name, seed, classes, scenarios, sellers, store, policy, directory):
    directory.mkdir()
    rows, variants = {}, {}
    for label, seller_cls in sellers.items():
        rows[label], variants[label] = benchmark.one_variant(
            seller_cls, label, deepcopy(scenarios), classes, store, policy)
        audit_status = Counter()
        invalid = None
        with (directory / f"{label}.jsonl").open("w", encoding="utf-8") as out:
            for record, sc in zip(rows[label], scenarios, strict=True):
                audit = private_audit(name, classes[sc["buyer"]], sc, store, record)
                record["buyer_utility_audit"] = audit
                audit_status[audit["status"]] += 1
                if audit["invalid_actions"] is not None:
                    invalid = (invalid or 0) + audit["invalid_actions"]
                out.write(json.dumps(record, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n")
        variants[label].update(buyer_audit_counts=dict(audit_status), invalid_buyer_actions=invalid)
        by_buyer = {}
        for family in classes:
            subset = [r for r in rows[label] if r["buyer"] == family]
            by_buyer[family] = {**benchmark.official_evaluate.summarise(subset),
                                "profit_total": sum(r["profit"] for r in subset),
                                "buyer_audit_counts": dict(Counter(r["buyer_utility_audit"]["status"] for r in subset))}
        variants[label]["by_buyer"] = by_buyer
    pairs = [(label, "A") for label in sellers if label != "A"]
    if "C" in sellers:
        pairs.extend([("D1", "C"), ("D2", "D1"), ("D3", "D2"), ("D4", "D3"), ("D4", "C")])
    comparisons = {f"{l}_vs_{r}": compare(rows[l], rows[r]) for l, r in pairs}
    result = {"panel": name, "seed": seed, "n": len(scenarios),
              "variants": variants, "comparisons": comparisons}
    write_json(directory / "summary.json", result)
    # Keep episode-level detail in the panel summaries and full raw transcripts.
    for diff in comparisons.values():
        diff.pop("changed_episodes")
    return result


def pooled_public(panels, label):
    public = [p for p in panels if p["panel"] == "public"]
    n = sum(p["n"] for p in public)
    diffs = [p["comparisons"][f"{label}_vs_A"] for p in public]
    baseline = sum(p["variants"]["A"]["profit_total"] for p in public)
    delta = sum(d["profit_delta"] for d in diffs)
    return {"n": n, "baseline_profit": baseline, "candidate_profit": baseline + delta,
            "profit_delta": delta, "profit_pct": percent(delta, baseline),
            "score_delta": sum(p["n"] * d["score_delta"] for p, d in zip(public, diffs)) / n,
            "value_delta": sum(p["n"] * d["value_delta"] for p, d in zip(public, diffs)) / n,
            "nonnegative_score_and_profit_seeds": sum(d["score_delta"] >= 0 and d["profit_delta"] >= 0 for d in diffs),
            "worst_seed_score_delta": min(d["score_delta"] for d in diffs),
            "worst_seed_profit_pct": min(d["profit_pct"] for d in diffs)}


def final_gate(panels, label, pooled):
    candidate = [p["variants"][label] for p in panels if p["panel"] == "public"]
    return {"pooled_score_at_least_5_points": pooled["score_delta"] >= 5,
            "pooled_profit_at_least_5_percent": pooled["profit_pct"] >= 5,
            "positive_pooled_value_delta": pooled["value_delta"] > 0,
            "four_joint_nonnegative_public_seeds": pooled["nonnegative_score_and_profit_seeds"] >= 4,
            "no_public_seed_below_minus_1_score": pooled["worst_seed_score_delta"] >= -1,
            "no_public_seed_below_minus_2_percent_profit": pooled["worst_seed_profit_pct"] >= -2,
            "zero_public_policy_truth_and_crashes": all(s["metrics"]["policy"] == s["metrics"]["truth"]
                                                      == s["seller_exceptions"] == 0 for s in candidate)}


def integrity_gate(panels, label):
    """Require complete candidate trace and assessed buyer checks across all panels."""
    criteria = {}
    trace_counts = Counter()
    for panel in panels:
        result = panel["variants"][label]
        trace_counts.update(result["verification_counts"])
        expected = panel["n"]
        public = panel["panel"] == "public"
        criteria[f"{panel['panel']}-seed{panel['seed']}"] = {
            "all_episodes_scored": result["metrics"]["n"] == expected,
            "zero_policy_truth_and_crashes": result["metrics"]["policy"] == result["metrics"]["truth"]
                                             == result["seller_exceptions"] == 0,
            "all_seller_traces_passed": result["verification_counts"] == {"passed": expected},
            "buyer_audit_coverage_as_declared": result["buyer_audit_counts"]
                                                == {("not_assessed" if public else "passed"): expected},
            "buyer_action_count_as_declared": result["invalid_buyer_actions"] == (None if public else 0),
        }
    return {"passed": all(all(checks.values()) for checks in criteria.values()),
            "trace_verification_counts": dict(trace_counts), "failed_trace_count": trace_counts["failed"],
            "by_panel": criteria}


def run(output, final=None):
    from counterproof.seller import Seller as PreviousSeller
    from counterproof.strategies import MarginSeller, ProbeSeller, FollowupSeller, EvidenceSeller

    sources = manifest()
    strategies = {"D1": MarginSeller, "D2": ProbeSeller, "D3": FollowupSeller, "D4": EvidenceSeller}
    sellers = {"A": benchmark.load_original()}
    if final:
        label = CHOICES[final]
        sellers[label] = strategies[label]
    else:
        sellers.update(C=PreviousSeller, **strategies)
    store, policy = benchmark.load_store(), benchmark.load_policy()
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    if any(output.iterdir()):
        raise ValueError(f"Choose an empty evidence directory to preserve existing runs: {output}")
    configs = []
    plan = []
    for name, seed, n, classes, generator in configurations(final):
        scenarios = generator(store, policy, n, seed, classes)
        encoded = json.dumps(scenarios, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
        configs.append((name, seed, classes, scenarios))
        plan.append({"panel": name, "seed": seed, "n": n, "buyers": list(classes),
                     "generator": generator.__module__ + "." + generator.__qualname__,
                     "scenarios_sha256": sha(encoded)})
    freeze = {"sources": sources, "panels": plan,
              "variants": {k: v.__module__ + "." + v.__qualname__ for k, v in sellers.items()},
              "mode": "final" if final else "development", "chosen": final,
              "python": platform.python_version(), "platform": platform.platform(),
              "created_at_utc": datetime.now(timezone.utc).isoformat()}
    write_json(output / "source-manifest.json", freeze)
    panels = []
    for name, seed, classes, scenarios in configs:
        print(f"Running {name} seed {seed} with {len(scenarios)} scenarios", flush=True)
        panels.append(run_panel(name, seed, classes, scenarios, sellers, store, policy,
                                output / f"{name}-seed{seed}"))
        if manifest() != sources:
            raise RuntimeError("Source manifest changed during measurement. The run is incomplete.")
    pooled = {label: pooled_public(panels, label) for label in sellers if label != "A"}
    summary = {"mode": freeze["mode"], "chosen": final, "panels": panels, "public_pooled": pooled,
               "integrity_gates": {label: integrity_gate(panels, label) for label in sellers if label != "A"},
               "source_stable": True, "claims": "Local scripted evidence. Family definitions are source-visible; "
               "their final outcomes were reserved. No hidden-agent claim. Custom utility diagnostics leave raw "
               "organizer scores intact. They replay the buyer and reuse its own authorization rules. "
               "Public buyer utility is unassessed. Scalar feasibility can overstate executable deals."}
    if final:
        gate = final_gate(panels, CHOICES[final], pooled[CHOICES[final]])
        summary["public_gate"] = {"passed": all(gate.values()), "criteria": gate}
    write_json(output / "summary.json", summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--final", choices=CHOICES, help="Only the already-selected frozen candidate")
    parser.add_argument("--output", type=Path, help="Empty destination for paired transcripts and summaries")
    args = parser.parse_args()
    directory = args.output or ROOT / "evidence" / ("profit-final" if args.final else "profit-development")
    result = run(directory, args.final)
    print(json.dumps({"output": str(directory), "public_pooled": result["public_pooled"],
                      "public_gate": result.get("public_gate")}, indent=2))


if __name__ == "__main__":
    main()
