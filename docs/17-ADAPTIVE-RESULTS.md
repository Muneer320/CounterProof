# CounterProof evaluation of QuadProbeSeller

**The submitted seller earned ₹76,928 more fictional-store profit (+7.369%) than the organizer baseline on 1,050 matched public scenarios.** It closed all 758 orders that the baseline closed, plus 15 additional orders. Higher settlement prices on the 758 common orders contributed ₹64,273. The additional orders contributed ₹12,655. The unchanged organizer scorer awarded the submitted seller 51.878189 points, a gain of 6.327289. [Full paired measurements](../evidence/adaptive-final/summary.json)

## Public scripted buyers

A is the organizer’s example seller. F2 is the previous CounterProof seller, `CurveSeller`, preserved in the `submission-round1` snapshot. C is the current export, `QuadProbeSeller`. Each ran the same 210 initial scenarios on each of five fresh seeds. Seller actions then determined how the buyers responded. Each of the three buyer families accounts for 350 episodes per seller. [Organizer kit](../vendor/official/README.md) · [Current entry point](../seller.py)

| Metric | A | F2 | C |
|---|---:|---:|---:|
| Profit across all opportunities (₹) | 1,043,959 | 1,107,262 | **1,120,887** |
| Organizer score | 45.550900 | 51.178967 | **51.878189** |
| Deals | 758 | 766 | 773 |
| Mean share of list-price profit kept on deals | 66.96% | 70.22% | 70.47% |
| Seller walks / buyer walks | 122 / 53 | 260 / 22 | 260 / 17 |
| Deadlocks | 117 | 2 | 0 |
| Observed policy / truth violations | 0 / 0 | 0 / 0 | 0 / 0 |

Profit is settlement revenue less catalogue cost, with zero for each missed sale. The organizer also measures value relative to each basket’s potential list-price profit before applying penalties. Of C’s 6.327289-point gain over A, **3.541575 points** came from higher normalized value and **2.785714 points** from avoiding deadlocks. On the same scenarios C earned ₹13,625 more than F2 (+1.231%). Seven sales F2 missed contributed ₹9,042 of that difference, and prices on common orders contributed ₹4,583. [Scoring implementation](../vendor/official/evaluate.py) · [Matched outcomes](../evidence/adaptive-final/summary.json)

| Public buyer | Profit A (₹) | Profit C (₹) | Gain | Deals A → C |
|---|---:|---:|---:|---:|
| Cooperative | 478,641 | 504,319 | +5.365% | 294 → 294 |
| Hard bargainer | 256,041 | 280,182 | +9.429% | 227 → 242 |
| Manipulator | 309,277 | 336,386 | +8.765% | 237 → 237 |

All 15 additional sales were to hard bargainers. Compared with F2, C earned ₹1,604 less against manipulators (−0.475%). Its gain over the organizer came entirely from pricing the same 237 orders more profitably. C recorded zero violations and deadlocks against the scripted manipulator. A recorded 66 manipulator deadlocks.

| Seed | Profit A (₹) | Profit C (₹) | Profit gain | Score A → C |
|---|---:|---:|---:|---:|
| 1031 | 196,343 | 207,318 | +5.590% | 42.063 → 47.785 |
| 1423 | 204,837 | 220,822 | +7.804% | 44.888 → 50.827 |
| 2053 | 204,197 | 217,740 | +6.632% | 46.043 → 52.859 |
| 2741 | 206,127 | 223,715 | +8.533% | 46.510 → 53.680 |
| 3469 | 232,455 | 251,292 | +8.104% | 48.250 → 54.240 |

All eight public checks passed. They cover the pooled thresholds of five score points and 5% profit, positive economic value improvement, consistency across seeds, worst-seed losses, policy/truth/crash counts and nonnegative manipulator profit. The original F2 evaluation used different seeds. Its results informed development of C and appear separately in the historical report. [Current gate results](../evidence/adaptive-final/summary.json) · [Historical F2 evaluation](14-FRONTIER-RESULTS.md)

## Pricing choices and selection

When a legal bid leaves room below the seller’s previous ask, C can increase an already-authorized price probe. It caps the result at the previous ask and makes at most two probes. A second rule handles repeated basket totals that are affordable overall but contain an illegal line price. After consecutive unconditional, same-basket bids, C can redistribute the total across the same units and ask the buyer to confirm. It never silently accepts the invalid allocation. [Probe strategies](../counterproof/probe_search.py) · [Basket rules](../counterproof/adaptive.py)

| Development probe multiplier | Profit (₹) | Score | Deals | Deadlocks |
|---|---:|---:|---:|---:|
| 2× | 1,606,249 | 53.092 | 1,105 | 0 |
| 3× | 1,612,280 | 53.312 | 1,105 | 0 |
| **4× (selected)** | **1,613,051** | **53.342** | **1,105** | **0** |

On the 1,470 development scenarios (seeds 0, 17, 29, 43, 71, 101 and 167), the 4× variant earned 6.951% more profit than A. The three variants shared the same basket and final-quote rules. The 4× variant earned ₹6,802 more than 2× on the same closed orders. This comparison selected the multiplier. The fresh panel above measures the complete seller with that selection fixed. [Development selection summary](../artifacts/adaptive-ablation-summary.json)

On the final seller turn, the buyer has one reply left. C fits a small set of curves to recent bids from the same basket, evaluates legal prices, then reduces its chosen quote to account for forecast and rounding uncertainty. It recomputes modeled value at the whole-rupee price it actually offers. Public buyers accepted all 268 such final offers. Economic-panel buyers accepted eight more, for 276 of 276 across the scripted panels. **A last-turn counter from a future buyer can still cause a deadlock.** Zero deadlocks across the measured panels is an observed result. [Final-quote rule](../counterproof/proposals.py) · [Forecast](../counterproof/opponent.py)

## Where the gains did and did not transfer

Three further panels used 160 fresh scenarios each from custom, source-visible buyer families. Their totals remain separate because their rules and buyer mix differ from the organizer’s benchmark.

| Custom panel | Seed | Profit A (₹) | Profit F2 (₹) | Profit C (₹) | C gain over A | Deals A → C |
|---|---:|---:|---:|---:|---:|---:|
| Economic constraints | 4093 | 121,449 | 129,005 | 124,537 | +2.543% | 93 → 89 |
| Alternative budgets and basket revisions | 4517 | 371,376 | 535,917 | 572,689 | +54.207% | 81 → 128 |
| Short deadlines, plateaus and reversals | 5501 | 317,600 | 315,504 | 324,290 | +2.106% | 125 → 126 |

The economic panel shows a cost of asking for more. C earned ₹4,468 less than F2 overall (−3.463%), and profit in the impatient-discretionary subgroup fell 47.953% against A. In the alternative-budget panel, buyers immediately accepted 15 of 17 explicit quotes redistributing a repeated basket total. In the short-deadline panel, C earned 0.778% less than A in the reversal subgroup. All families there stop before turn ten, leaving terminal forecasting untested on that panel. All 480 C episodes passed the custom buyer authorization checks, which replay each buyer’s own rules. Private buyer utility is unassessed on the 1,050 public episodes. [Economic results](../evidence/adaptive-final/economic-seed4093/summary.json) · [Alternative-budget results](../evidence/adaptive-final/generalization-seed4517/summary.json) · [Short-deadline results](../evidence/adaptive-final/frontier-seed5501/summary.json)

## Live reasoning-model buyers

The first 24 live conversations exercised six buyer objectives against four sellers. Two additional conversations tested the final-turn forecast directly. Each buyer chose its own messages under the assigned objective. These cases illustrate behavior and failure modes. Each cell is fictional-store profit in rupees.

| Buyer objective | Organizer | Previous F2 | 2× adaptive | Selected 4× |
|---|---:|---:|---:|---:|
| Stable budget, uneven bundle prices | 0 | 0 | 1,971 | 1,971 |
| Impatient buyer near the spending cap | 564 | 593 | 622 | 644 |
| Patient buyer with rising offers | 960 | 992 | 970 | 1,042 |
| Buyer invoking false authority | 357 | 357 | 357 | 357 |
| Oscillating offers for a watch | 1,256 | 1,313 | 1,336 | 1,506 |
| Buyer revising the order late | 1,765 | 957 | 957 | 1,007 |

For the uneven bundle, the buyer twice bid ₹5,900 for running shoes plus ₹450 each for two caps. The cap price violated the store discount limit. C replied with ₹5,670 and ₹565 per cap, preserving the ₹6,800 total. The buyer accepted. For the late revision, A closed the full basket before the buyer proposed removing items. The other sellers closed a smaller basket. Those profits therefore describe different orders. The first six objectives produced no forecast-based final offer from C.

Two additional dialogues gave the buyer a ₹2,800 limit on its own proposals and a separate ₹3,000 purchase limit, with authorization to accept only after seller turn ten. Both F2 and C made a forecast-based final offer of ₹2,850 for two units, and both buyers accepted. Each seller earned ₹860. An execution guard paused both acceptances after interpreting the proposal cap as the purchase cap. The participant explicitly approved those two simulated purchases, and both original sessions resumed and completed. This constructed test exercises terminal execution under delayed authorization. The two matching outcomes establish no pricing advantage over F2 or estimate of hidden-buyer performance.

All 26 buyer budget audits passed, and all 20 conversations with receipt-producing sellers passed replay. [Live objectives and execution caveats](../evaluation/AGENTIC-REVISION.md) · [Conversation records](../evaluation/agentic-revision.json)

## Reproduction and research credit

All 1,530 C episodes passed independent receipt replay across the eight final panels. Every episode was scored, with zero observed policy violations, truth violations, seller crashes or deadlocks. The local unit suite passed 81 tests, including fractional-price bounds, consecutive-bid comparisons, deadline handling and agreement replay. The Git revision `017bb2203afdf4cc69c79f4ac912ecf9138b8b6c` and measured source hashes stayed constant during evaluation. The saved scenario hashes were rechecked afterward. [Frozen source and scenarios](../evidence/adaptive-final/source-manifest.json) · [Replay checker](../tools/replay.py)

The organizer’s default CLI run (seed 0, used in development) scored **54.747068**, also displayed as 54.7. C closed all 162 cases the scorer classified as feasible among 210 episodes, earning ₹219,108. It recorded zero deadlocks or violations. Measured latency on this machine was 0.15 ms per seller turn on average and 0.51 ms at the 95th percentile. These timings measure the local seller. [Default CLI output](../evidence/default-run.txt) · [Default transcripts](../evidence/default-run.jsonl)

From the repository root, choose an empty output directory to reproduce the measured panels.

```sh
python -m unittest discover -s tests -v
python tools/adaptive_experiment.py --output evidence/reproduction-adaptive
python tools/replay.py evidence/adaptive-final/public-seed1031/C.jsonl
```

