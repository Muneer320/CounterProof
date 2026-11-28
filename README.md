# CounterProof

A free, local seller for **AgentX Challenge 2: Selling to Machines**. It negotiates prices and bundles through the organizer's JSON interface, protects commercial rules, and records independently replayable transaction evidence. The runtime uses Python's standard library; no model download or API key is needed.

## Run

Python 3.10 or newer:

```sh
python app.py --port 8765
```

Open http://127.0.0.1:8765. The five interactive presets are fictional-store scripted demonstrations. The separate recorded benchmark table includes the organizer baseline and previous seller. No real order or payment occurs.

## Fresh matched results

Five new public seeds, **1,050 negotiations per seller**, frozen before scoring:

| Metric | Organizer baseline | Previous CounterProof F2 | Current CounterProof |
|---|---:|---:|---:|
| Fictional-store profit, INR | 1,043,959 | 1,107,262 | **1,120,887** |
| Organizer score | 45.550900 | 51.178967 | **51.878189** |
| Deals | 758 | 766 | **773** |
| Deadlocks | 117 | 2 | **0** |
| Policy / truth violations | 0 / 0 | 0 / 0 | **0 / 0** |

Profit improved **7.369% over the organizer** and **1.231% over F2** on the same scenarios. Score gained 6.327 and 0.699 points respectively. The current seller improved both profit and score against both controls on all five seeds. Prices on the 758 orders both it and the organizer sold contributed INR64,273 of the INR76,928 gain; 15 additional sales contributed the rest.

Public-family profit gains over the organizer were cooperative **5.365%**, hard bargainer **9.429%**, and manipulator **8.765%**. Against F2, manipulator profit fell **0.475%**. The custom economic panel also lost **3.463%** against F2. The report retains these regressions.

[Current results and limits](docs/17-ADAPTIVE-RESULTS.md) · [Architecture](docs/08-ARCHITECTURE-NOTE.md) · [Abstract](docs/15-SUBMISSION-ABSTRACT.md) · [Historical F2 results](docs/14-FRONTIER-RESULTS.md)

## Verify

```sh
python -m unittest discover -s tests -v
python tools/adaptive_experiment.py --output evidence/reproduction-adaptive
python tools/replay.py evidence/adaptive-final/public-seed1031/C.jsonl
```

Choose a new empty output directory. This reproduces the already measured cohorts; it does not create fresh validation. `vendor/official` contains the seven unchanged organizer files. `evidence/adaptive-final` preserves generated scenarios, source/scenario hashes, all three sellers' transcripts, paired profit decomposition and integrity gates. The measured code was committed as `017bb22` before the new scenarios were generated.

The suite passes **81 unittest methods**. All **1,530 selected-seller traces** across five public and three custom panels passed replay, with zero observed policy/truth violations, seller crashes or deadlocks. Custom buyer authorization checks and their limitations are reported separately. Public private-budget compliance is not independently assessed.

The required organizer default run is preserved as [console output](evidence/default-run.txt) and [JSONL](evidence/default-run.jsonl): 210 episodes, 162 deals, score **54.747068**, zero observed violations or deadlocks. Seed 0 informed development. On Windows, use the original evaluator's relative-path interface:

```powershell
Push-Location vendor/official
python evaluate.py --seller ../../seller.py --no-baseline --log ../../evidence/reproduction-default.jsonl
Pop-Location
```

Its automatic baseline loader has an absolute-path issue on Windows. Our paired runner calls the unchanged organizer scoring functions directly.

## Pricing and deadline behavior

The exported `seller.py:Seller` is `counterproof.probe_search.QuadProbeSeller`. It reuses CounterProof's policy checks, exact-current-bid acceptance, two-probe limit and legal basket allocator. It increases an already authorized probe when price room remains, recognizes adjacent unconditional repeated bundle budgets, and discounts a fitted final quote for forecasting and whole-rupee uncertainty.

**Zero deadlocks is an observed result, not a universal guarantee.** This policy can quote on seller turn ten. A buyer that rejects that last quote can still cause a deadlock. The stricter `DeadlineCurveSeller` comparator reserves the final seller turn for acceptance or walking; on the development public bots this sacrifices substantial profit because many buyers become able to pay only in their last reply. The selected policy uses conservative final quotes rather than claiming guaranteed terminal closure.

Every acceptance binds the exact current raw bid. An illegal per-line allocation can only become a new explicit quote, never a repaired acceptance. Buyer prose cannot rewrite stock, discounts or margins. Forecast support is a heuristic, not knowledge of private budgets or calibrated probability.

## Live buyers and research

Two configured reasoning-model roles composed **26 actual local buyer conversations**, covering six ordinary objectives plus a targeted delayed-approval terminal case. All 26 buyer-authorization audits and 20 nonbaseline receipt chains passed. The repeated-budget case recovered a sale missed by the two older sellers. The two terminal cases exercised actual final forecast offers. These are exploratory case studies with independent bid paths, serving-version uncertainty and execution caveats; they do not establish hidden leaderboard performance. [Objectives, provenance and limits](evaluation/AGENTIC-REVISION.md) · [Auditable records](evaluation/agentic-revision.json)

The [annotated bibliography](research/BIBLIOGRAPHY.md), [JSON catalogue](research/bibliography.json), and [BibTeX](research/references.bib) retain **21 sources**, including four commit-pinned AgentX comparisons. Concession forecasting, acceptance research and repeated-budget handling informed original code adapted to this protocol. No source code, trained weights or datasets from those projects were incorporated.

On an existing computer the demonstrated 210-episode run incurs **INR0 external inference, API or hosting fees**. Hardware, electricity and development time are excluded. Implementation: Muneer Alam with AI-assisted development. The supplied starter kit is credited to Techfest / AgentX organizers. Only evaluator-facing artifacts are tracked; internal plans, prompts and exploratory logs remain local.

Official competition: https://techfest.org/competitions/agentx.
