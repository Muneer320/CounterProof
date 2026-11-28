# CounterProof

A free/local seller agent for **AgentX Challenge 2: Selling to Machines**. CounterProof learns a short-horizon price forecast from the current conversation, chooses a legal final quote against rejection risk, and independently verifies the exact transaction. It uses only Python's standard library.

## Run the local demo

Python 3.10 or newer; no packages, model weights, API keys or network inference:

```sh
python app.py --port 8765
```

Open http://127.0.0.1:8765. These are fictional-store, scripted-buyer demonstrations. The separately recorded benchmark table includes actual profit and the previous seller. No real orders are placed.

## Measured results

One frozen comparison, five fresh public seeds, **1,050 negotiations per seller**:

|Metric|Organizer baseline|CounterProof CurveSeller|
|---|---:|---:|
|Fictional-store profit, INR|1,054,037|**1,125,302**|
|Official score|46.456|**52.324**|
|Closed deals|772|781|
|Deadlocks|110|2|
|Policy / truth violations|0 / 0|0 / 0|

Profit improved **6.761%** and score improved **5.868 points**. Profit gains by public family: cooperative **3.045%**, hard bargainer **11.871%**, manipulator **7.267%**. All five seeds improved profit. The predeclared aggregate +5-point/+5%-profit gate passed. Better prices on identical orders contributed INR54,878 of the INR71,265 gain; these are not merely avoided-deadlock points.

[Full results and limitations](docs/14-FRONTIER-RESULTS.md) · [Architecture](docs/08-ARCHITECTURE-NOTE.md) · [Abstract](docs/15-SUBMISSION-ABSTRACT.md) · [Annotated bibliography](research/BIBLIOGRAPHY.md)

## Verify and reproduce

```sh
python -m unittest discover -s tests -v
python tools/frontier_experiment.py --final curve --output evidence/reproduction-frontier
python tools/replay.py evidence/frontier-final/public-seed233/F2.jsonl
```

Use a new empty output directory. This reproduces the already measured cohorts; it does not create fresh validation. The original organizer harness, generator, scorer and catalogue remain unchanged in `vendor/official`. Full final logs, generated scenarios, source hashes, paired price/sale effects and gate results are in `evidence/frontier-final`.

The actual organizer default run is preserved as [console output](evidence/default-run.txt) and [transcripts](evidence/default-run.jsonl): 210 scenarios, seed 0, score **54.181293**, 161 deals, one deadlock and no policy/truth violations. Seed 0 informed development. On Windows, run its interface with a relative path to avoid its original absolute-path loader bug:

```powershell
Push-Location vendor/official
python evaluate.py --seller ../../seller.py --no-baseline --log ../../evidence/reproduction-default.jsonl
Pop-Location
```

Our comparison runner calls the unchanged scoring functions directly. The exported `seller.py:Seller` is `counterproof.frontier.CurveSeller`. Legacy strategy classes and comparison helpers remain only to make the ablation and regression tests reproducible; the current experiment command above is the supported benchmark entrypoint.

## Design and evidence boundaries

- Every offered or accepted line respects stock, list ceiling, maximum discount and category margin. Buyer prose cannot rewrite the merchant's policy.
- Acceptance binds a valid current raw bid exactly. Basket reductions require an explicit new quote; stale or malformed bids can never authorize acceptance.
- The forecast fits a flat path and six simple concession curves, with explicit uncertainty, stall handling and bounded stale evidence. Its weights/support are heuristic assumptions, not calibrated knowledge of private buyer budgets.
- The suite passes **71 unittest methods**. An independent sweep checks the same **759 price/stock inputs across all 100 products** on each of three candidate policies. Those counts overlap. All **1,530 final selected-seller traces** verify, with no observed violations or crashes.
- Three separate custom scripted panels and twelve actual reasoning-buyer conversations are reported separately. None of those live CurveSeller conversations emitted a terminal forecast offer. An artificial delayed-funding buyer exposed a missed sale. These tests do not establish hidden-LLM performance, universal coverage, optimal profit or a guaranteed win.

The current source distribution contains evaluator-facing material only. A clearly filtered [public source manifest](evidence/frontier-final/source-manifest-public.json) preserves measured runtime/scorer/scenario hashes; private working plans and full internal provenance remain outside this public history. [Supplementary buyer objectives and diagnostics](evaluation/BUYER-OBJECTIVES.md) support inspection of the actual conversations.

Implementation: Muneer Alam with AI-assisted development. The supplied starter kit is credited to the Techfest/AgentX organizers. Public research informed the approach; no code, weights or dataset from the listed research projects was incorporated. See the bibliography, JSON catalogue and BibTeX for source-specific influence and limits.

Official competition: https://techfest.org/competitions/agentx.
