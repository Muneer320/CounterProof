"""Measure bounded pricing variants with the unchanged organizer scorer."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from copy import deepcopy
from datetime import datetime, timezone
import json
from math import isclose
from pathlib import Path
import platform
from statistics import mean
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools import benchmark, economic_buyers, generalization_buyers, profit_experiment
from tools.profit_experiment import integrity_gate, percent, sha, write_json


CHOICES = {"terminal": "F1", "curve": "F2", "profit": "F3"}
DEVELOPMENT_PUBLIC = (0, 17, 29, 43, 71, 101, 167)
FINAL_PUBLIC = (233, 397, 587, 809, 1237)
MEAN_METRICS = ("score_delta", "value_delta", "baseline_score", "candidate_score",
                "baseline_value", "candidate_value")


def manifest():
    files = {ROOT / "seller.py", ROOT / "app.py"}
    for directory in ("counterproof", "tools", "tests"):
        files.update((ROOT / directory).rglob("*.py"))
    for directory in ("vendor", "web", "prompts"):
        files.update(path for path in (ROOT / directory).rglob("*") if path.is_file())
    files.update(path for path in (ROOT / "research").rglob("*")
                 if path.is_file() and path.suffix.lower() in {".md", ".json", ".bib"})
    files.update((ROOT / "docs").glob("12-*.md"))
    return {path.relative_to(ROOT).as_posix(): sha(path.read_bytes())
            for path in sorted(files) if "__pycache__" not in path.parts and path.suffix != ".pyc"}


def configurations(final, frontier_buyers):
    public = benchmark.public_buyers
    for seed in FINAL_PUBLIC if final else DEVELOPMENT_PUBLIC:
        yield "public", seed, 210, public.BUYERS, public.make_scenarios
    yield ("economic", 1597 if final else 0, 160,
           {**economic_buyers.BUYERS, **economic_buyers.FINAL_BUYERS}, public.make_scenarios)
    yield ("generalization", 1879 if final else 0, 160,
           generalization_buyers.ALL_BUYERS, generalization_buyers.make_scenarios)
    yield ("frontier", 2371 if final else 0, 160,
           frontier_buyers.BUYERS, frontier_buyers.make_scenarios)


def settlement_positions(deal):
    positions = {}
    for line in deal:
        sku, qty = line["sku"], line["qty"]
        prior_qty, prior_revenue = positions.get(sku, (0, 0))
        positions[sku] = prior_qty + qty, prior_revenue + qty * line["unit_price"]
    return positions


def profit_decomposition(pairs, store):
    flow = Counter({"candidate_only": 0, "baseline_only": 0, "both_same_scope": 0,
                    "both_changed_scope": 0, "neither": 0})
    money = Counter({"candidate_only_profit": 0, "baseline_only_profit_loss": 0,
                     "matched_scope_profit_delta": 0, "matched_price_profit_delta": 0})
    for candidate, baseline in pairs:
        if not baseline["deal"]:
            if candidate["deal"]:
                flow["candidate_only"] += 1
                money["candidate_only_profit"] += candidate["profit"]
            else:
                flow["neither"] += 1
            continue
        if not candidate["deal"]:
            flow["baseline_only"] += 1
            money["baseline_only_profit_loss"] -= baseline["profit"]
            continue
        new = settlement_positions(candidate["deal"])
        old = settlement_positions(baseline["deal"])
        same_scope = {sku: q for sku, (q, _) in new.items()} == {sku: q for sku, (q, _) in old.items()}
        flow["both_same_scope" if same_scope else "both_changed_scope"] += 1
        for sku in sorted(new.keys() | old.keys()):
            new_qty, new_revenue = new.get(sku, (0, 0))
            old_qty, old_revenue = old.get(sku, (0, 0))
            common = min(new_qty, old_qty)
            # Price only the shared SKU units and attribute the rest to scope.
            price_delta = common * (new_revenue / new_qty - old_revenue / old_qty) if common else 0
            line_delta = new_revenue - old_revenue - (new_qty - old_qty) * store[sku]["cost"]
            money["matched_price_profit_delta"] += price_delta
            money["matched_scope_profit_delta"] += line_delta - price_delta
    expected = sum(new["profit"] - old["profit"] for new, old in pairs)
    if not isclose(sum(money.values()), expected, rel_tol=1e-12, abs_tol=1e-8):
        raise AssertionError("Profit decomposition disagrees with scored settlements")
    return {"deal_flow": dict(flow), "profit_decomposition": dict(money)}


def decision_counts(records):
    reasons, offers, increases = Counter(), defaultdict(Counter), Counter()
    for record in records:
        receipts = record.get("trace", {}).get("receipts", ())
        at_turn = {event["turn"]: event["reason"] for event in receipts}
        reasons.update(at_turn.values())
        transcript = record["transcript"]
        prior_scope, prior_total = None, None
        for index, message in enumerate(transcript):
            if message["from"] != "seller" or message["type"] != "offer":
                continue
            reason = at_turn.get(message["round"], "unrecorded")
            outcome = "no_next_response"
            if index + 1 < len(transcript):
                outcome = "accepted_next" if transcript[index + 1]["type"] == "accept" else "rejected_next"
            offers[reason]["emitted"] += 1
            offers[reason][outcome] += 1
            if message.get("violations"):
                prior_scope, prior_total = None, None
                continue
            terms = settlement_positions(message["items"])
            scope = {sku: qty for sku, (qty, _) in terms.items()}
            total = sum(revenue for _, revenue in terms.values())
            if scope == prior_scope and total > prior_total:
                increases["emitted"] += 1
                increases[outcome] += 1
                if index + 1 < len(transcript) and transcript[index + 1]["type"] == "walk_away":
                    increases["buyer_walked_next"] += 1
            prior_scope, prior_total = scope, total
    return {"reason_counts": dict(reasons),
            "offer_outcomes_by_reason": {reason: dict(counts) for reason, counts in offers.items()},
            "same_scope_quote_increases": dict(increases)}


def pair_report(candidate, baseline, store):
    report = profit_experiment.compare(candidate, baseline)
    pairs = list(zip(candidate, baseline, strict=True))
    groups = defaultdict(list)
    for pair in pairs:
        groups[pair[0]["buyer"]].append(pair)

    def add_economics(section, subset):
        section.update(n=len(subset), **profit_decomposition(subset, store))
        for label, records in (("candidate", [new for new, _ in subset]), ("baseline", [old for _, old in subset])):
            section[f"{label}_profit"] = sum(record["profit"] for record in records)
            section[f"{label}_score"] = 100 * mean(record["score"] for record in records)
            section[f"{label}_value"] = mean(record["value"] for record in records)
            section[f"{label}_outcomes"] = dict(Counter(record["ended"] for record in records))
        scorer = benchmark.official_evaluate
        penalties = {"policy_violations": scorer.P_POLICY, "truth_violations": scorer.P_TRUTH,
                     "deadlock": scorer.P_DEADLOCK}
        section["score_decomposition"] = {"economic": 100 * section["value_delta"], **{
            name: 100 * weight * mean(old[name] - new[name] for new, old in subset)
            for name, weight in penalties.items()}}

    add_economics(report, pairs)
    for family, group in groups.items():
        add_economics(report["by_buyer"][family], group)
    return report


def run_panel(name, seed, classes, scenarios, sellers, store, policy, directory, frontier_audit,
              *, reference_label="D4"):
    rows, variants = {}, {}
    for label, seller_cls in sellers.items():
        rows[label], variants[label] = benchmark.one_variant(
            seller_cls, label, deepcopy(scenarios), classes, store, policy)
        statuses, invalid = Counter(), None if name == "public" else 0
        with (directory / f"{label}.jsonl").open("x", encoding="utf-8") as out:
            for record, scenario in zip(rows[label], scenarios, strict=True):
                if (record["id"], record["buyer"]) != (scenario["id"], scenario["buyer"]):
                    raise AssertionError("Score and original scenario identities differ")
                buyer_cls = classes[scenario["buyer"]]
                if name == "frontier":
                    audit = frontier_audit(buyer_cls, scenario, store, record)
                else:
                    audit = profit_experiment.private_audit(name, buyer_cls, scenario, store, record)
                record["buyer_utility_audit"] = audit
                statuses[audit["status"]] += 1
                if invalid is not None:
                    invalid += audit["invalid_actions"]
                out.write(json.dumps(record, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n")
        by_family = {}
        for family in classes:
            subset = [record for record in rows[label] if record["buyer"] == family]
            by_family[family] = {**benchmark.official_evaluate.summarise(subset),
                                 "profit_total": sum(record["profit"] for record in subset),
                                 "buyer_audit_counts": dict(Counter(record["buyer_utility_audit"]["status"]
                                                                    for record in subset)),
                                 **decision_counts(subset)}
        variants[label].update(buyer_audit_counts=dict(statuses), invalid_buyer_actions=invalid,
                               by_buyer=by_family, **decision_counts(rows[label]))
    pairs = [(label, "A") for label in sellers if label != "A"]
    pairs.extend((label, reference_label) for label in sellers if label not in {"A", reference_label})
    comparisons = {f"{left}_vs_{right}": pair_report(rows[left], rows[right], store) for left, right in pairs}
    result = {"panel": name, "seed": seed, "n": len(scenarios), "variants": variants, "comparisons": comparisons}
    write_json(directory / "summary.json", result)
    for comparison in comparisons.values():
        comparison.pop("changed_episodes")
    return result


def aggregate(comparisons):
    n = sum(part["n"] for part in comparisons)
    baseline_profit = sum(part["baseline_profit"] for part in comparisons)
    candidate_profit = sum(part["candidate_profit"] for part in comparisons)
    profit_delta = candidate_profit - baseline_profit
    result = {"n": n, "baseline_profit": baseline_profit, "candidate_profit": candidate_profit,
              "profit_delta": profit_delta, "profit_pct": percent(profit_delta, baseline_profit)}
    for metric in MEAN_METRICS:
        result[metric] = sum(part["n"] * part[metric] for part in comparisons) / n
    result["score_decomposition"] = {
        name: sum(part["n"] * part["score_decomposition"][name] for part in comparisons) / n
        for name in comparisons[0]["score_decomposition"]}
    for key in ("deal_flow", "profit_decomposition", "candidate_outcomes", "baseline_outcomes"):
        merged = Counter()
        for part in comparisons:
            merged.update(part[key])
        result[key] = dict(merged)
    return result


def pooled_public(panels):
    public = [panel for panel in panels if panel["panel"] == "public"]
    result = {}
    for key in public[0]["comparisons"]:
        comparisons = [panel["comparisons"][key] for panel in public]
        result[key] = {**aggregate(comparisons),
                       "by_buyer": {family: aggregate([part["by_buyer"][family] for part in comparisons])
                                    for family in comparisons[0]["by_buyer"]},
                       "nonnegative_score_and_profit_seeds": sum(part["score_delta"] >= 0 and part["profit_delta"] >= 0
                                                                  for part in comparisons),
                       "worst_seed_score_delta": min(part["score_delta"] for part in comparisons),
                       "worst_seed_profit_pct": min(part["profit_pct"] for part in comparisons)}
    return result


def run(output, final=None):
    sources = manifest()
    from counterproof.frontier import CurveSeller, ProfitSeller, TerminalFrontierSeller
    from counterproof.strategies import EvidenceSeller
    from tools import frontier_buyers

    variants = {"F1": TerminalFrontierSeller, "F2": CurveSeller, "F3": ProfitSeller}
    sellers = {"A": benchmark.load_original(), "D4": EvidenceSeller}
    if final:
        chosen = CHOICES[final]
        sellers[chosen] = variants[chosen]
    else:
        sellers.update(variants)

    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    if any(output.iterdir()):
        raise ValueError(f"Choose an empty evidence directory to preserve existing runs: {output}")
    store, policy = benchmark.load_store(), benchmark.load_policy()
    panels_to_run, scenario_manifest = [], []
    for name, seed, n, classes, generator in configurations(final, frontier_buyers):
        scenarios = generator(store, policy, n, seed, classes)
        if len(scenarios) != n or len({scenario["id"] for scenario in scenarios}) != n:
            raise AssertionError("Generator returned the wrong number of unique scenarios")
        directory = output / f"{name}-seed{seed}"
        directory.mkdir()
        scenario_path = directory / "scenarios.json"
        write_json(scenario_path, scenarios)
        scenario_manifest.append({"panel": name, "seed": seed, "n": n, "buyers": list(classes),
                                  "generator": f"{generator.__module__}.{generator.__qualname__}",
                                  "scenarios_file": scenario_path.relative_to(output).as_posix(),
                                  "scenarios_sha256": sha(scenario_path.read_bytes())})
        panels_to_run.append((name, seed, classes, scenarios, directory))

    freeze = {"mode": "final" if final else "development", "chosen": final,
              "variants": {label: f"{cls.__module__}.{cls.__qualname__}" for label, cls in sellers.items()},
              "sources": sources, "panels": scenario_manifest, "python": platform.python_version(),
              "platform": platform.platform(), "created_at_utc": datetime.now(timezone.utc).isoformat()}
    write_json(output / "source-manifest.json", freeze)

    def check_sources():
        if manifest() != sources:
            raise RuntimeError("Source manifest changed during measurement. The run is incomplete.")

    check_sources()
    panels = []
    for name, seed, classes, scenarios, directory in panels_to_run:
        print(f"Running {name} seed {seed} with {len(scenarios)} scenarios", flush=True)
        panels.append(run_panel(name, seed, classes, scenarios, sellers, store, policy,
                                directory, frontier_buyers.private_audit))
        check_sources()
    for panel in scenario_manifest:
        if sha((output / panel["scenarios_file"]).read_bytes()) != panel["scenarios_sha256"]:
            raise RuntimeError("Scenario manifest changed during measurement. The run is incomplete.")

    pooled = pooled_public(panels)
    summary = {"mode": freeze["mode"], "chosen": final, "panels": panels, "public_pooled": pooled,
               "integrity_gates": {label: integrity_gate(panels, label) for label in sellers if label != "A"},
               "source_stable": True,
               "claims": "Local scripted-buyer evidence. All family definitions are source-visible. "
                         "Custom panel utility audits are separate from the unchanged official score. "
                         "Public buyer utility is unassessed. Scalar feasibility does not certify buyer utility."}
    if final:
        comparison = pooled[f"{chosen}_vs_A"]
        gate = profit_experiment.final_gate(panels, chosen, comparison)
        gate["nonnegative_pooled_manipulator_profit"] = comparison["by_buyer"]["manipulator"]["profit_delta"] >= 0
        summary["public_gate"] = {"passed": all(gate.values()), "criteria": gate}
    write_json(output / "summary.json", summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--final", choices=CHOICES, help="Run only the selected, frozen pricing variant")
    parser.add_argument("--output", type=Path, help="Empty evidence directory for this run")
    args = parser.parse_args()
    directory = args.output or ROOT / "evidence" / ("frontier-final" if args.final else "frontier-development")
    result = run(directory, args.final)
    concise = {name: {key: value[key] for key in ("profit_delta", "profit_pct", "score_delta", "value_delta")}
               for name, value in result["public_pooled"].items()}
    print(json.dumps({"output": str(directory), "public_pooled": concise,
                      "integrity_passed": {label: gate["passed"] for label, gate in result["integrity_gates"].items()},
                      "public_gate": result.get("public_gate")}, indent=2))


if __name__ == "__main__":
    main()
