"""Compare CounterProof with the organizer baseline on identical public scenarios."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "vendor" / "official"))
sys.path.insert(0, str(ROOT))
import buyers
import evaluate as official
import example_seller
from harness import load_policy, load_store
from seller import Seller


def compare(seed=0, n=210, log=None):
    store, policy = load_store(), load_policy()
    scenarios = buyers.make_scenarios(store, policy, n, seed)
    variants = {}
    output = []
    for name, cls in (("baseline", example_seller.Seller), ("counterproof", Seller)):
        rows, results, _ = official.run(cls, scenarios, buyers.BUYERS, store, policy)
        profit = sum(line["qty"] * (line["unit_price"] - store[line["sku"]]["cost"])
                     for row in rows for line in (row["deal"] or []))
        variants[name] = dict(official.summarise(rows), profit=profit)
        if log:
            output.extend(dict(variant=name, **row, transcript=result["transcript"])
                          for row, result in zip(rows, results))
    if log:
        log = Path(log)
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in output), encoding="utf8")
    baseline = variants["baseline"]["profit"]
    return {"seed": seed, "negotiations_per_seller": n, "variants": variants,
            "profit_gain_percent": 100 * (variants["counterproof"]["profit"] - baseline) / baseline if baseline else None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--n", type=int, default=210)
    parser.add_argument("--log", type=Path, help="Optional JSONL path for both sellers' transcripts")
    args = parser.parse_args()
    if args.n < 1:
        parser.error("--n must be positive")
    print(json.dumps(compare(args.seed, args.n, args.log), indent=2))


if __name__ == "__main__":
    main()
