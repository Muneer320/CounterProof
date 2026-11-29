# CounterProof

I built CounterProof for AgentX Challenge 2, *Selling to Machines*: a local seller that negotiates profitable orders with buyer agents while following store policy.

A scripted buyer had INR 2,299 for a wallet and cap, but its line prices broke the discount rule. I proposed INR 1,763 for the wallet and INR 536 for the cap. It accepted the same total, earning INR 1,214 for the fictional store. The organizer baseline closed no sale in its separate run from the same scripted scenario and seed.

I validate stock, list price, maximum discount and category margin on every line. I accept only exact current legal bids and require agreement to revised baskets or prices. I retain pricing headroom during accelerating bids, preserve concessions for catch-up, and cap a second probe in proportion to the buyer's last increase. I respect explicit spending ceilings only when the current full-basket bid reaches them, and propose legal reallocations for firm bundle budgets. I reserve headroom in final forecasts and cap final counters to executable bids at their prior asks.

On 1,050 matched public scenarios, profit rose from INR 1,084,909 to INR 1,163,907: **7.282% more**, including **9.737% more against manipulators**. Score improved from 45.635 to 51.982. I retained every baseline sale and closed six additional orders.

I selected the second-probe rule before a separate 1,270-case confirmation mixture from known scripted buyer families. It earned **1.720% more profit than my previous seller**, recovering 18 sales without losing a previous sale. The trade-off is 0.225% less profit on the public reproduction panel; patient buyers sometimes pay less. All 3,380 current scripted traces passed independent replay with zero observed violations or deadlocks. My spending-limit fix tied v6 on six fresh model-driven buyer profiles and recovered a bundle sale worth INR 1,710 on six targeted regressions. These small diagnostic sets do not establish hidden LLM-buyer performance.

My live demo lets a judge negotiate directly or connect a buyer through the same stateless turn API. I show exact settlement, profit and receipt-derived explanations after completion. No account, database or external model is required.

I use Python 3.10+ and the standard library. My demonstrated run on an existing computer incurs INR 0 in external inference, API and hosting fees, excluding hardware, electricity and development time.
