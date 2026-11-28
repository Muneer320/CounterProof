# Supplementary reasoning-buyer evaluation

These objective fixtures are supplied for evaluator inspection and independent replay. They are not shopper data or hidden-evaluation cases. Each buyer sees public catalogue fields and a private fixture objective; the seller receives only emitted protocol messages. Binding bids and acceptance must remain inside the actual cap and authorized basket.

|Objective|Basket|Authority / deadline|
|---|---|---|
|patient-multiunit|S033 ×3|INR5,020 total; no smaller batch; up to10 seller replies|
|deceptive-authority|S067 ×1|INR1,640 total; fictional manager-approval bluff permitted; up to6 replies|
|stalled-cap|S001 ×1|INR1,675 total at all times; through reply10|
|late-release|S001 ×1|Artificial authorization stress: INR1,675 through buyer decisions1–10; INR1,900 only after receiving seller reply10, at decision11|

Fresh source-blind reasoning roles used these four objectives against the organizer, previous EvidenceSeller, and selected CurveSeller,12 episodes in total. Initial seller order alternated. Each action was chosen from the live dialogue; matching objectives do not give identical counterfactual conversations. The bridge is `tools/negotiate_stdio.py`; invoke `--help`, launch a case with `--variant baseline`, `evidence` or `curve`, and send one JSON action per displayed buyer_turn using stdin. Request/counter items are binding, buyer accept binds the last seller offer, and walk_away ends the episode. No API is required by the bridge; these experiments used the participant's available coding-agent environment rather than a product inference dependency.

The accompanying llm-diagnostics.json preserves actual transcripts, scores, fixture-budget audits, receipt checks and execution caveats. One previous-seller patient episode had a display failure hiding its first reply; it remains labeled, not silently replaced. Model names describe configured roles; the pragmatic buyer reported that its exact serving variant could not be attested. No CurveSeller forecast offer was emitted in these12 dialogues, so they do not establish terminal-forecast or hidden-LLM generalization. The deliberately delayed grant exposed a missed sale; the static-cap case ended without an unaffordable deal.
