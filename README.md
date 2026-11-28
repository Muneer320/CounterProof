# CounterProof

Historical revision: internal workflow and superseded experiment artifacts are omitted from the published history. Use repository HEAD for current evidence and supported reproduction commands.

A local seller for AgentX Challenge 2. It negotiates JSON baskets, preserves commercial limits, records exact decisions, and compares outcomes with the unchanged organizer evaluator. The exported `Seller` is `EvidenceSeller`. Python 3.10+ standard library; no package installation, API key or network inference.

## Run

```powershell
python app.py --port 8765
```

Open http://127.0.0.1:8765. Presets are fictional-store scripted simulations. The saved table is a separate frozen public benchmark and includes profit. Operator receipts are not buyer messages. No real orders are placed.

## Actual results

Five fresh public seeds, 1,050 matched negotiations per seller:

|Metric|Organizer|CounterProof|
|---|---:|---:|
|Official score|46.159|49.482|
|Fictional-store profit, INR|1,092,264|1,106,590|
|Closed deals|766|767|
|Deadlocks|119|0|
|Policy / truth violations|0 / 0|0 / 0|

Profit improves **1.312%** and score improves **3.323 points**. All five seeds improve in both, but the declared +5-point/+5%-profit target fails. Most of the score gain comes from avoiding deadlocks. Manipulator profit still regresses. Separate reserved economic families improve 2.564% in profit; reserved generalization families tie. Read the full results, failures and coverage.

## Verify and reproduce

```powershell
python -m unittest discover -s tests -v
```

Use a new empty output directory. This reproduces the already used final panel; it does not create fresh validation. Historical measurements are described here; superseded raw experiment artifacts are omitted from this filtered publication. Use repository HEAD for current evidence and supported reproduction commands.

Default organizer output is preserved in `evidence/default-run.jsonl`: 210 negotiations, score 51.978742, 161 deals, zero observed violations/deadlocks. Seed 0 informed development. Reproduce the organizer interface on Windows:

```powershell
Push-Location vendor/official
python evaluate.py --seller ../../seller.py --no-baseline --log ../../evidence/reproduction-default.jsonl
Pop-Location
```

The organizer's absolute-path class loader breaks automatic baseline comparison on Windows. Relative paths with `--no-baseline` work; our paired sidecar calls its unchanged scoring functions. All seven supplied kit files are byte-identical and remain credited to the AgentX organizers.

## Strategy and evidence

The policy keeps spread instead of dropping unconditionally to the floor, probes clean legal bids at most twice, respects explicit firm/immediate purchase signals, and uses current price movement for a bounded final counter. It never receives buyer private caps, scenario personas or future messages. Impossible quantity expansions may provide weak unit-price evidence only for a new legal offer; raw acceptance remains exact. Complete reductions require an explicit new basket offer, which does not undercut the current legal bid. Arbitrary language comprehension is limited.

The suite passes 56 test methods. An independent 759-case catalogue check also passed on the selected candidate across all 100 products. All 1,210 final candidate traces verify. Differently prompted independent model authors generated protocol, economic and generalization cases. Two models also played 12 actual buyer conversations; these exposed defects and became development evidence. Those live logs predate the final fixes and do not validate current LLM-buyer performance. No model was trained.

Official challenge: https://techfest.org/competitions/agentx.
