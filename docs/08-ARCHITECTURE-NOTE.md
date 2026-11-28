# CounterProof architecture note

AgentX Challenge 2. Current local deterministic candidate, 29 November 2026.

**Flow:** buyer JSON → bounded input and active basket → exact bid acceptance or explicit legal counter → grounded text → private receipt → unchanged organizer harness → independent replay.

Trusted store/policy snapshots define `ceil(max(cost/(1-margin), list*(1-max_discount))) ≤ unit_price ≤ list`. Offered and accepted lines must also meet stock, positive whole quantity, uniqueness and finite numeric rules. Buyer prose cannot modify policy. Exact current structured bids bind accepts; repaired or stale bids cannot. A complete reduced basket requires an explicit replacement offer. Costs and internal receipts are never sent to the buyer.

**Selected policy:** EvidenceSeller retains ordinary quarter-gap spread through the penultimate turn. At most two small probes can improve a clean legal bid, with limited uplift and time for a response. Explicit firm/immediate buying signals favor acceptance; negation and deferred intent have focused regressions. A revised basket quote cannot undercut its current legal bid. At the final turn, current same-scope bid growth may justify a new legal counter priced at half projected headroom above the floor, capped by the next ordinary ask. A bounded allocator respects line floors/ceilings and spends representable residue.

History resets after actual scope changes. A unique positive unit price on an objectively impossible quantity expansion can be weak forecasting evidence at the existing quantity, never permission for acceptance or expansion. Ordinary feasible quantity changes are conditional and are not normalized. Missing usable current evidence means walk. These are observable heuristics, not private-budget knowledge or general language understanding; final offers and probes can still lose deals.

**Measured evidence:** the once-run final public panel used five fresh seeds and 1,050 matched episodes per seller. Official score: organizer 46.159, CounterProof 49.482; profit improves 1.312%; deadlocks 119→0; no observed policy/truth violations. The declared +5-point/+5%-profit target fails and manipulator profit regresses. Separate reserved economic families improve 2.564% profit; reserved generalization families tie. All 1,210 final candidate traces verify.

Independent model authors supplied varied scripted attacks and utility cases; 56 unittest methods pass. The selected candidate also passes 759 catalogue boundary probes across all 100 products. Two models played 12 actual buyer conversations through a local bridge; those exposed defects and became development evidence before the final fixes. They are not validation of current hidden-LLM performance.

Seller, CLI and localhost viewer share the same core. The receipt checker independently recomputes commercial arithmetic and binds current input, action, accepted terms, ordering and terminal result. Hashes identify supplied snapshots and records, not authenticity. Source/scenario manifests and raw organizer outputs accompany measurements. Python 3.10+ standard library only; no paid API, package installation or network inference. These results describe this historical revision; see repository HEAD for current results.
