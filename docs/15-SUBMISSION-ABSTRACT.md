# CounterProof

In the final round of a negotiation, a buyer offered ₹3,040 for four units. The store’s lowest permitted total was ₹3,132. CounterProof used the buyer’s earlier bids to quote ₹3,360. The buyer accepted, and the store earned ₹920. The organizer’s example seller earned ₹732 on the same order.

CounterProof addresses AgentX Challenge 2, *Selling to Machines*. It negotiates with buyer agents while enforcing the store’s stock, discount and margin rules on every offer and acceptance. A buyer can revise a basket, but the seller must quote the new terms explicitly. Each agreement is tied to the current structured bid or the seller’s last explicit offer. An independent replay checker verifies those terms against the catalogue and policy.

Our pricing strategy uses the fact that the buyer can still answer the seller’s final quote. It estimates the next bid from recent offers for the same basket, compares legal prices against the risk of rejection, and walks away when the evidence cannot justify another offer. The seller runs locally using the Python standard library. On an existing computer, the demonstrated 210-negotiation run costs ₹0 in external inference, API and hosting fees. This estimate excludes hardware, electricity and development time.

We selected the strategy on 1,470 development scenarios, then compared it with the baseline on 1,050 matched scenarios from five fresh seeds. Profit rose from ₹1,054,037 to ₹1,125,302, a 6.761% gain. The organizer score rose from 46.456 to 52.324. Deals increased from 772 to 781, and deadlocks fell from 110 to two. Most additional profit came from better prices on orders both sellers closed. All 1,530 candidate traces across the public and custom panels passed replay, with zero observed policy or truth violations.

Twelve live buyer conversations exposed a limit of the strategy. When a buyer could unlock extra funds only after receiving a final quote, CounterProof walked away and missed a profitable sale. The benchmark gains measure performance against the organizer’s scripted buyers.
