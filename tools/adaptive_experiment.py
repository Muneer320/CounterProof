"""Measure the frozen adaptive seller on fresh, matched public and custom panels."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

FINAL_PUBLIC = (1031, 1423, 2053, 2741, 3469)
EXCLUDED_DIRECTORIES = {"__pycache__", "docs", "prompts"}


def digest_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_manifest():
    files = {ROOT / "seller.py", ROOT / "app.py"}
    for directory in ("counterproof", "tools", "tests"):
        files.update((ROOT / directory).rglob("*.py"))
    files.update(path for path in (ROOT / "vendor" / "official").rglob("*") if path.is_file())
    manifest = {}
    for path in sorted(files):
        relative = path.relative_to(ROOT)
        if path.suffix != ".pyc" and not EXCLUDED_DIRECTORIES.intersection(relative.parts):
            manifest[relative.as_posix()] = digest_file(path)
    return manifest


def git_head():
    """Record Git provenance when running from a repository checkout."""
    try:
        result = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT,
                                capture_output=True, text=True, check=True)
    except (FileNotFoundError, subprocess.CalledProcessError):
        return None
    return result.stdout.strip()


def observed_deadlock_gate(panels, label):
    by_panel = {}
    for panel in panels:
        metrics = panel["variants"][label]["metrics"]
        by_panel[f"{panel['panel']}-seed{panel['seed']}"] = {
            "episodes": metrics["n"], "deadlocks": metrics["deadlocks"]}
    deadlocks = sum(result["deadlocks"] for result in by_panel.values())
    return {"passed": deadlocks == 0, "deadlocks": deadlocks,
            "episodes": sum(result["episodes"] for result in by_panel.values()),
            "by_panel": by_panel,
            "scope": "Observed scripted episodes only. A final quote can still be rejected."}


def run(output):
    sources = source_manifest()
    head = git_head()

    from counterproof.frontier import CurveSeller
    from seller import Seller
    from tools import benchmark, economic_buyers, frontier_buyers, generalization_buyers
    from tools.frontier_experiment import FINAL_PUBLIC as PREVIOUS_FINAL_PUBLIC
    from tools.frontier_experiment import pooled_public, run_panel
    from tools.profit_experiment import final_gate, integrity_gate, write_json

    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    if any(output.iterdir()):
        raise ValueError(f"Choose an empty evidence directory to preserve existing runs: {output}")

    sellers = {"A": benchmark.load_original(), "F2": CurveSeller, "C": Seller}
    store, policy = benchmark.load_store(), benchmark.load_policy()
    public = benchmark.public_buyers
    configs = [("public", seed, 210, public.BUYERS, public.make_scenarios) for seed in FINAL_PUBLIC]
    configs.extend((
        ("economic", 4093, 160,
         {**economic_buyers.BUYERS, **economic_buyers.FINAL_BUYERS}, public.make_scenarios),
        ("generalization", 4517, 160,
         generalization_buyers.ALL_BUYERS, generalization_buyers.make_scenarios),
        ("frontier", 5501, 160, frontier_buyers.BUYERS, frontier_buyers.make_scenarios),
    ))

    plan, scenario_manifest = [], []
    for name, seed, n, classes, generator in configs:
        scenarios = generator(store, policy, n, seed, classes)
        if len(scenarios) != n or len({scenario["id"] for scenario in scenarios}) != n:
            raise AssertionError("Generator returned the wrong number of unique scenarios")
        directory = output / f"{name}-seed{seed}"
        directory.mkdir()
        scenario_path = directory / "scenarios.json"
        write_json(scenario_path, scenarios)
        scenario_manifest.append({
            "panel": name, "seed": seed, "n": n, "buyers": list(classes),
            "generator": f"{generator.__module__}.{generator.__qualname__}",
            "scenarios_file": scenario_path.relative_to(output).as_posix(),
            "scenarios_sha256": digest_file(scenario_path),
        })
        plan.append((name, seed, classes, scenarios, directory))

    prior_public = {"seeds": list(PREVIOUS_FINAL_PUBLIC), "role": "development_informed"}
    freeze = {
        "mode": "final", "chosen": "C", "git_head": head,
        "variants": {label: f"{cls.__module__}.{cls.__qualname__}" for label, cls in sellers.items()},
        "previous_final_public": prior_public, "sources": sources, "panels": scenario_manifest,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "python": platform.python_version(), "platform": platform.platform(),
    }
    write_json(output / "source-manifest.json", freeze)

    def check_sources():
        if source_manifest() != sources or git_head() != head:
            raise RuntimeError("Source manifest or Git HEAD changed during measurement. The run is incomplete.")

    panels = []
    check_sources()
    for name, seed, classes, scenarios, directory in plan:
        print(f"Running {name} seed {seed} with {len(scenarios)} scenarios", flush=True)
        panels.append(run_panel(name, seed, classes, scenarios, sellers, store, policy,
                                directory, frontier_buyers.private_audit, reference_label="F2"))
        check_sources()
    for panel in scenario_manifest:
        if digest_file(output / panel["scenarios_file"]) != panel["scenarios_sha256"]:
            raise RuntimeError("Scenario manifest changed during measurement. The run is incomplete.")

    pooled = pooled_public(panels)
    comparison = pooled["C_vs_A"]
    criteria = final_gate(panels, "C", comparison)
    criteria["nonnegative_pooled_manipulator_profit"] = comparison["by_buyer"]["manipulator"]["profit_delta"] >= 0
    summary = {
        "mode": "final", "chosen": "C", "git_head": head,
        "previous_final_public": prior_public, "source_stable": True, "scenarios_stable": True,
        "panels": panels, "public_pooled": pooled,
        "public_gate": {"passed": all(criteria.values()), "criteria": criteria},
        "deadlock_gate": observed_deadlock_gate(panels, "C"),
        "integrity_gates": {label: integrity_gate(panels, label) for label in ("F2", "C")},
        "claims": "Local scripted-buyer evidence using the unchanged organizer scorer. "
                  "The public seeds are fresh and the custom buyer families are source-visible. "
                  "Separate custom buyer audits assess utility. Public buyer utility is unassessed.",
    }
    write_json(output / "summary.json", summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "evidence" / "adaptive-final",
                        help="Empty evidence directory for this run")
    args = parser.parse_args()
    summary = run(args.output)
    metrics = ("profit_pct", "profit_delta", "score_delta", "value_delta")
    print(json.dumps({
        "output": args.output.name,
        "public_pooled": {name: {key: values[key] for key in metrics}
                          for name, values in summary["public_pooled"].items()},
        "public_gate": summary["public_gate"]["passed"],
        "deadlock_gate": summary["deadlock_gate"]["passed"],
        "integrity_gates": {label: gate["passed"] for label, gate in summary["integrity_gates"].items()},
    }, indent=2))


if __name__ == "__main__":
    main()

