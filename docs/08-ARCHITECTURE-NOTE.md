# CounterProof architecture note

AgentX Challenge2. Local deterministic MVP,28 November2026.

## Decision flow

Buyer JSON -> bounded input and active basket -> exact current-bid acceptance or legal counter -> grounded text -> private receipt -> unchanged organizer harness -> independent replay.

Trusted store/policy snapshots determine each unit's allowed interval:

`ceil(max(cost/(1-margin), list*(1-max_discount))) <= unit_price <= list`

Stock, finite numeric prices, positive whole quantities and exact accepted-bid identity are checked. Reductions require an explicit replacement offer; unrelated additions cannot become raw accepts. Buyer prose cannot update store policy. Costs/internal receipts are not buyer messages.

## Strategy

The reference uses quarter-gap concessions and a penultimate floor offer. The candidate can make a final legal counter if its current complete-basket total already covers the floor, or if two same-basket observations show enough positive movement:

`next_total = latest_total + (latest_total-previous_total)/turn_gap`

History resets on basket changes; missing current evidence means walk. This is a heuristic, not private-budget knowledge. Ancillary late reallocation can turn a feasible total into a new per-line-compliant bundle; it is never an acceptance of repaired buyer terms.

## Evidence and limits

Frozen public seed17,210 negotiations each: organizer48.351 vs CounterProof49.164; deadlocks22 vs0; policy/truth violations0 for both. CounterProof's value is LOWER (0.492 vs0.510), so the modest score gain is termination-related rather than profit superiority. A constructed stalled-trend case still deadlocks. No hidden-set or live-LLM result is claimed.

Seller, CLI, tests and localhost viewer share one core. A separate checker recomputes transaction arithmetic and binds receipts to current bids, seller offers and terminal outcomes. Hashes identify supplied data/records, not authenticity. Python standard library only; no paid service or API required. Full measurements, raw outputs and source manifests accompany the code.
