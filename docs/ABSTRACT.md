# CounterProof

I built CounterProof for AgentX Challenge 2, *Selling to Machines*: a local seller that negotiates profitable orders with buyer agents while following store policy.

A buyer offered INR 6,800 for running shoes and two caps. Its total could support a sale, but INR 450 per cap violated the discount limit. I proposed INR 5,670 for the shoes and INR 565 per cap. The buyer accepted the same total, earning INR 1,971 for the fictional store. The organizer baseline missed the sale in a separate conversation with the same buyer objective.

I validate every line against stock, list price, discount and category margin. I accept only the exact current legal bid. A revised basket or reallocated price requires explicit agreement. I retain pricing headroom while bids accelerate, preserve deferred concessions for later catch-up, and use bounded probes and conservative forecast quotes. My independent replay checker verifies transaction terms. My demo explains profit in rupees and compares actual settlements without treating different baskets as identical orders.

I fixed the seller before evaluating 1,050 matched public scenarios from five new seeds. Profit rose from INR 1,084,909 to INR 1,166,527: **7.523% more**, including **9.737% more against manipulators**. Score improved from 45.635 to 52.114. I retained every public baseline sale and closed six additional orders. Against my previous seller on the same cases, profit improved a further 1.841%.

All 1,530 selected-seller traces across public and custom panels passed replay, with zero observed violations, crashes or deadlocks. Some custom cases still underperform baseline. Forecast support remains heuristic; a final quote can be rejected, and hidden performance is unknown.

I use Python 3.10+ and the standard library. On an existing computer, my demonstrated run incurs INR 0 in external inference, API and hosting fees, excluding hardware, electricity and development time.
