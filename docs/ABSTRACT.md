# CounterProof

I built CounterProof for AgentX Challenge 2, *Selling to Machines*: a local seller that negotiates profitable orders with buyer agents while following store policy.

A buyer offered INR 6,800 for running shoes and two caps. Its total could support a profitable sale, but INR 450 per cap violated the discount limit. When the buyer repeated its budget, I quoted INR 5,670 for the shoes and INR 565 per cap. The buyer accepted the same INR 6,800 total, earning INR 1,971 for the fictional store. The organizer baseline missed the sale in a separate conversation with the same buyer objective.

My seller validates every line against stock, list price, maximum discount and category margin. I accept only the exact current legal bid. A revised basket or a repaired price allocation requires an explicit replacement offer. I use bounded price probes to retain margin and comparable observed bids to forecast a final quote, reduced for uncertainty. A separate replay checker verifies transaction terms and terminal outcomes.

I compared the selected strategy with the organizer baseline on 1,050 matched public scenarios from five fresh seeds. Profit increased from INR 1,043,959 to INR 1,120,887, a 7.369% gain. Score rose from 45.551 to 51.878, and deals increased from 758 to 773. Against the scripted manipulator, profit improved 8.765%. I observed no policy violations, truth violations, crashes or deadlocks across 1,530 public and custom scenarios. I also exercised the seller with separate live buyer conversations. These local results do not establish hidden leaderboard performance, and a rejected final quote can still deadlock.

I use Python 3.10+ and the standard library, with no API keys or model downloads. On an existing computer, my demonstrated 210-negotiation run incurs INR 0 in external inference, API and hosting fees. This estimate excludes hardware, electricity and development time.
