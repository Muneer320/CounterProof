# CounterProof architecture

I built CounterProof as the local seller for AgentX Challenge 2, *Selling to Machines*. The organizer loads `seller.py:Seller`. I use Python 3.10+ and the standard library, with fresh state for every negotiation.

**Transaction handling.** I separate message handling in `counterproof/protocol.py` from pricing in `counterproof/negotiation.py`. Offers and acceptances satisfy stock, list price, discount and category margin. My whole-rupee floor is the ceiling of the greater of `cost / (1 - minimum margin)` and `list price × (1 - maximum discount)`. I accept only the exact current bid; revised baskets need a new agreement.

**Profit retention.** I use at most two ordinary probes, capped by the preceding ask. The second requested increase is at most half the buyer's preceding per-unit increase. I preserve offered fractions and accept the current bid when rounding leaves no increase. A stated spending ceiling stops probing only when the whole current bid reaches it; ambiguous or higher ceilings preserve negotiation. Sustained acceleration below the floor can defer a concession; I retain it for catch-up on a stall or urgency. Repeated feasible totals or consecutive firm bids can support a new legal allocation across the same units, requiring explicit acceptance.

**Deadline pricing.** I forecast from comparable observed bids and reserve the larger of INR 2 per unit and 0.5% of basket list price. A separate final counter requires rising observations, no stated hard limit, prices capped by the prior ask and a modeled score above certain acceptance. Forecasts are heuristic; a rejected final quote can still deadlock.

**Manual and machine buyers.** I replay bounded buyer history through the unchanged official harness in `manual.py`. The shared turn API pauses for input and preserves the final buyer response after ten seller turns. No database or session server is needed. I reveal owner economics and receipt-derived explanations after completion. The browser supports reducing a basket; growth requires restarting.

**Verification and cost.** My independent checker validates exact agreements and receipt chains. All 3,380 current scripted traces and 12 model-driven diagnostic traces passed replay with zero observed violations or deadlocks. Public profit exceeds baseline by 7.282%; the second-probe change improves a separate confirmation mixture by 1.720% versus my previous seller, with a small public price giveback. My demonstrated run costs INR 0 in external inference, API and hosting fees, excluding hardware, electricity and development.
