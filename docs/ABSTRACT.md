# CounterProof

I built CounterProof for AgentX Challenge 2, *Selling to Machines*: a local seller that negotiates profitable orders with buyer agents while following store policy.

A scripted buyer had INR 2,299 for a wallet and cap, but its line prices broke the discount rule. I proposed INR 1,763 for the wallet and INR 536 for the cap. It accepted the same total, earning INR 1,214 for the fictional store. The organizer baseline closed no sale in its separate run from the same scripted scenario and seed.

I validate stock, list price, maximum discount and category margin on every line. I accept only exact current legal bids and require agreement to revised baskets or prices. I use bounded price probes, retain concessions while bids accelerate and catch up when progress stalls. I respect explicit spending ceilings only when the full-basket bid reaches them. Firm or repeated bundle budgets can support a new legal price allocation requiring buyer acceptance.

On 1,050 matched public scenarios, profit rose from INR 1,084,909 to INR 1,166,942: **7.561% more**, including **10.023% more against manipulators**. Score improved from 45.635 to 52.089. I retained every baseline sale and closed six additional orders. All 9,212 scripted traces and 18 model-driven diagnostic traces passed independent replay with zero observed violations or deadlocks. These tests do not establish hidden LLM-buyer performance; a rejected final forecast quote can still deadlock.

My live demo lets a judge watch a baseline comparison, negotiate directly or connect a buyer through the same stateless turn API. I show exact settlement, profit and receipt-derived explanations after completion. No account, database or external model is required.

I use Python 3.10+ and the standard library. My demonstrated run on an existing computer incurs **INR 0 in external inference, API and hosting fees**, excluding hardware, electricity and development.
