# CounterProof evaluation

Historical report for the previous F2 seller, preserved at the `submission-round1` Git tag. Its measurements and source hashes describe that snapshot. Use that tag to inspect the original source and default outputs; the [current seller and results](17-ADAPTIVE-RESULTS.md) are documented separately.

On five fresh seeds of the AgentX public benchmark, CounterProof earned **₹71,265 more fictional-store profit (+6.761%)** than the organizer baseline. The organizer score increased **5.868 points**. Better prices on the same orders accounted for ₹54,878 of the gain. The sellers faced the same initial scenarios, and the organizer’s unchanged harness and scoring functions evaluated each resulting negotiation. [Benchmark summary](https://github.com/Muneer320/CounterProof/blob/submission-round1/artifacts/benchmark-summary.json) · [Full measurements](../evidence/frontier-final/summary.json)

## Public benchmark

A is the organizer’s example seller. D4 is CounterProof’s previous seller, `EvidenceSeller`. F2 is the submitted `CurveSeller`. Each played 210 scenarios per seed, for a total of 1,050 per seller. Each buyer family contributed 350 scenarios.

| Measure | A | D4 | F2 |
|---|---:|---:|---:|
| Fictional-store profit (₹) | 1,054,037 | 1,053,720 | **1,125,302** |
| Organizer score | 46.456244 | 49.225495 | **52.323874** |
| Mean normalized economic value | 0.490753 | 0.492255 | 0.523715 |
| Deals | 772 | 766 | 781 |
| Deadlocks | 110 | 0 | 2 |
| Seller walks / buyer walks | 106 / 62 | 263 / 21 | 246 / 21 |
| Policy / truth violations | 0 / 0 | 0 / 0 | 0 / 0 |

Profit sums quantity × (settlement price − unit cost) over actual sales. Missed sales earn zero. Value divides profit by the original sellable basket’s potential list-price profit, then averages across all opportunities. The official score also penalizes violations and deadlocks. F2’s **5.867630-point** gain over A comprised **3.296201 points** from economic value and **2.571429 points** from fewer deadlocks. An explicit walk and a deadlock both earn zero profit. Only the deadlock incurs the extra score penalty. [Organizer scorer](../vendor/official/evaluate.py)

| Public buyer | Profit A (₹) | Profit F2 (₹) | Change | Deals A → F2 |
|---|---:|---:|---:|---:|
| Cooperative | 471,112 | 485,459 | +3.045% | 296 → 296 |
| Hard bargainer | 316,128 | 353,657 | +11.871% | 244 → 255 |
| Manipulator | 266,797 | 286,186 | +7.267% | 232 → 230 |

The sellers both closed 770 orders with identical items and quantities. Different prices on those orders earned F2 an additional ₹54,878. Eleven F2-only sales added ₹17,383, and two A-only sales cost F2 ₹996. Both sellers missed the remaining 267 orders. All eleven additional sales were to hard bargainers. Both lost sales and both F2 deadlocks occurred against manipulators.

| Public seed | Score A → F2 | Score gain | Profit gain |
|---|---:|---:|---:|
| 233 | 46.365 → 52.844 | +6.479 | +9.512% |
| 397 | 41.043 → 46.591 | +5.548 | +5.352% |
| 587 | 50.119 → 55.184 | +5.065 | +5.075% |
| 809 | 48.040 → 52.883 | +4.843 | +5.049% |
| 1237 | 46.715 → 54.118 | +7.403 | +8.419% |

All eight predeclared checks passed. The thresholds required at least five score points and 5% profit on the pooled panel, positive pooled value, and at least four seeds with nonnegative changes in both score and profit. The other four checks limited the worst individual losses to one score point and 2% profit, required zero public policy violations, truth violations and seller crashes, and required nonnegative pooled manipulator profit. These thresholds apply to the local benchmark. Hidden leaderboard buyers have not been measured. [Gate outcomes](../evidence/frontier-final/summary.json)

## Which pricing change helped?

We compared three fixed candidates on seven development seeds (0, 17, 29, 43, 71, 101 and 167). These 1,470 public scenarios include earlier evaluation cohorts that had informed development. F2 had the highest pooled profit and score, so we selected it before the fresh panel and kept the pricing rules fixed.

| Seller | Difference in policy | Development profit (₹) | Gain over A | Score |
|---|---|---:|---:|---:|
| D4 | Capped a final quote near halfway between the floor and projected willingness | 1,530,224 | +1.459% | 50.178 |
| F1 | Could quote up to a linear projection, subject to legal line prices | 1,571,716 | +4.210% | 51.194 |
| **F2** | Compared legal final quotes across fitted concession curves and charged for rejection risk | **1,604,920** | **+6.412%** | **53.004** |
| F3 | Also compared the profit of accepting an executable bid with that of another counter | 1,594,301 | +5.708% | 52.652 |

F3 earned ₹10,619 less than F2 during development. On the fresh public panel F2 gained ₹71,582 (+6.793%) over D4. Scripted buyers accepted 279 of F2’s 281 forecast-based final offers on their next reply. In seed 233, episode `neg-002`, a hard bargainer moved from ₹2,760 to ₹3,040 for four units. The floor was ₹3,132, F2 quoted ₹3,360, and the buyer accepted. F2 earned ₹920 against A’s ₹732. The forecast support assigned to a quote is a heuristic. The observed acceptance rate applies to these public scripts. [Development comparison](../artifacts/ablation-summary.json) · [Matched episode, second record](../evidence/frontier-final/public-seed233/F2.jsonl)

## Custom scripted buyers

Each panel used 160 fresh scenarios from families whose implementations were visible during development. Each has its own seed and buyer distribution. We report these profits separately from the organizer benchmark.

| Panel | Seed | A (₹) | D4 (₹) | F2 (₹) | F2 change vs A |
|---|---:|---:|---:|---:|---:|
| Economic constraints and revised orders | 1597 | 116,869 | 128,764 | 129,164 | +10.520% |
| Alternative baskets, budgets and deadlines | 1879 | 347,088 | 492,152 | 492,152 | +41.795% |
| Reversals, plateaus and early deadlines | 2371 | 324,719 | 325,482 | 325,482 | +0.235% |

Most of the economic gain was already present in D4. Revised baskets account for the generalization gain, where D4 and F2 earned exactly the same profit. All four families in the third panel stop before the seller’s tenth turn. Consequently, zero F2 terminal forecast offers occurred there. Its reversal subgroup lost 1.908% against A. Terminal forecasting under an actual reversal at the seller’s deadline remains an open test. All 480 F2 records passed the custom buyer authorization checks. All replay buyer transitions; the economic/generalization audits reuse their authorization rules, while the frontier audit also independently recomputes exact scope and budget arithmetic. Public scripted buyers had no independent private-budget audit. [Economic panel](../evidence/frontier-final/economic-seed1597/summary.json) · [Generalization panel](../evidence/frontier-final/generalization-seed1879/summary.json) · [Reversal and deadline panel](../evidence/frontier-final/frontier-seed2371/summary.json)

## Live buyer conversations

Two reasoning-model buyer roles played four objectives against A, D4 and F2, for twelve conversations. Roles were configured as GPT-6.2 Astra and GPT-6.1 Sol. Exact serving variants were unverified. The buyers shared an objective across sellers and composed their bids independently. For one patient-buyer D4 conversation, the buyer’s view did not display the first seller reply. These case studies measure individual outcomes.

| Buyer objective | A profit (₹) | D4 profit (₹) | F2 profit (₹) |
|---|---:|---:|---:|
| Patient buyer purchasing three units | 1,425 | 1,578 | 1,521 |
| Buyer invoking false authority | 362 | 406 | 382 |
| Fixed budget below the floor | 0 | 0 | 0 |
| Extra funds available only after a final quote | 927 | 0 | 0 |

The last two objectives started the buyer with a ₹1,675 cap. In the late-release case, an artificial rule authorized ₹1,900 only in the reply to a final quote. The baseline made such a quote and sold at ₹1,770. F2 walked after the stalled bid and foreclosed the sale. The fixed-cap case produced no deals for any seller. No F2 conversation produced a forecast-based terminal **offer**. Its observed terminal-offer success therefore comes from the scripted tests. All twelve buyer budget audits passed and all eight D4/F2 conversations passed receipt replay. The baseline does not emit these receipts.

## Verification and reproduction

All 1,530 F2 traces passed independent replay, comprising 1,050 public and 480 custom episodes. The organizer checker recorded zero policy and truth violations. The transcripts contained zero seller crashes. Replay checks specified transaction invariants relative to the supplied store and policy. The test suite passed 71 unittest methods, including independently authored protocol, forecast and replay tests. A catalogue sweep exercised 759 inputs across all 100 products for each of F1, F2 and F3. The inputs overlap across candidates.

The experiment froze SHA-256 hashes of source and generated scenarios before scoring, checked the source after each panel, and rechecked every scenario file at the end. The source stayed stable throughout. The measured version was committed after the run. The public manifest identifies unchanged measured runtime/scoring files, scenario hashes and the digest of the full original manifest. Internal workflow files are omitted, and post-run editorial metadata changes carry separate publication hashes. [Public manifest](../evidence/frontier-final/source-manifest-public.json)

From the repository root, use a new empty output directory for a rerun. This reproduces the recorded scenarios.

```sh
python -m unittest discover -s tests -v
python tools/frontier_experiment.py --final curve --output evidence/reproduction-frontier
python tools/replay.py evidence/frontier-final/public-seed233/F2.jsonl
```

The organizer’s default 210-episode run on seed 0 scores **54.181293** for the submitted seller. Seed 0 informed development. The default output is distinct from the five-seed fresh result above. [Default organizer output](https://github.com/Muneer320/CounterProof/blob/submission-round1/evidence/default-run.txt) · [Default transcripts](https://github.com/Muneer320/CounterProof/blob/submission-round1/evidence/default-run.jsonl)

## Research credit

Yu, Ren and Zhang’s work on concession paths motivated fitting alternative price trajectories to observed bids. Dave de Jonge’s BINGO motivated comparing certain profit with the risk of another bargaining turn, while MiCRO informed the stall diagnostic. CounterProof’s basket handling, seven paths, weights, support discounts, legal-offer search and scoring rule are original implementations. These are adaptations to AgentX’s protocol. The bibliography credits 17 sources, including evaluation influences and alternatives considered. We copied no code, weights or data from those references. The supplied challenge harness, buyers and scorer are credited separately to the organizers. [Annotated bibliography and primary sources](../research/BIBLIOGRAPHY.md) · [Organizer kit](../vendor/official/README.md)
