# CounterProof architecture

I implement `seller.py:Seller` with Python 3.10+ and the standard library. Each negotiation starts with fresh state.

**Transactions and policy.** I separate message handling in `counterproof/protocol.py` from pricing in `counterproof/negotiation.py`. Every offer and acceptance satisfies stock, list price, discount and category margin. I calculate a whole-rupee floor from the greater of `cost / (1 - minimum margin)` and `list price × (1 - maximum discount)`, conservatively matching the organizer's float checks. I accept only the exact current legal bid; revised baskets require a new agreement. Unambiguous INR strings and extraneous lines can support a fresh current-basket quote, preserving the ordinary ask and requiring agreement.

**Pricing.** I use at most two ordinary probes, capped by the preceding ask. The second increase is at most half the buyer's preceding per-unit increase. I preserve offered fractions and accept the current bid when rounding leaves no increase. An explicit spending ceiling stops probing only when the whole current bid reaches it. Accelerating bids below the floor can defer concessions, retained for catch-up on a stall or urgency. Repeated feasible totals or consecutive firm bids can support a legal reallocation across the same units, requiring explicit acceptance.

**Deadline handling.** I forecast comparable observed bids in `counterproof/opponent.py` and reserve the larger of INR 2 per unit and 0.5% of basket list price. A final counter to a legal bid requires rising observations, no stated hard limit, prices capped by the prior ask and a modeled score above certain acceptance. Support is heuristic; a rejected final quote can still deadlock.

**Demo and API.** I replay bounded buyer history through the unchanged official harness in `manual.py`. The shared turn API preserves the final buyer response after ten seller turns, without a database or stored session. Owner economics and explanations appear after completion. Basket reductions are supported; growth requires restarting.

**Verification and cost.** My independent checker validates exact agreements and receipt chains. It checks consistency rather than transcript authenticity or optimality. My demonstrated run costs INR 0 in external inference, API and hosting fees, excluding hardware, electricity and development.
