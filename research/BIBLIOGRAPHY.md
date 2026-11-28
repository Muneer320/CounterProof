# CounterProof research bibliography

All sources were accessed on 29 November 2026. Each reference ID is also a key in the [JSON catalogue](bibliography.json) and [BibTeX bibliography](references.bib). The [measured implementation report](../docs/14-FRONTIER-RESULTS.md) defines F1 as terminal spread retention, F2 as uncertainty-aware forecasting and F3 as the comparison between accepting a current bid and making a counteroffer. These mappings identify intellectual influences and do not assert that every experimental candidate qualified for export.

For a judge asking **where the pricing rule came from**, start with YuRenZhang2013 and deJongeBINGO. The prior seller's half-surplus limit motivated F1 locally. The external work informed how to estimate the next bid and how to compare certain profit against an uncertain counter. CounterProof supplied the basket representation, legal price bounds, cost and score calculation, model weights, staleness rules, policy checks and evaluation. For **where the performance numbers came from**, use the project's own benchmark results. The external studies establish no expected percentage improvement for this seller.

The catalogue covers external research used or deliberately considered for this revision. The organizer supplied the separate local challenge kit and scoring implementation, documented in [supplied evaluation kit](../vendor/official/README.md). No source code, weights, datasets, paper figures or substantial external text from these research references was copied into the project. Unknown publication dates and unverified licenses are left explicit. Repository owners and publishers are labeled where a personal author was not established.

## YuRenZhang2013

**An Adaptive Bilateral Negotiation Model Based on Bayesian Learning**  
Chao Yu, Fenghui Ren, Minjie Zhang. 2013. DOI `10.1007/978-3-642-30737-9_5`. Also indexed as AAB, Yu–Ren–Zhang.

Updates beliefs about an opponent’s price and deadline by comparing historical bids with fitted concession paths. Single-issue, time-dependent bids. Conditional basket prices and nonmonotone behavior undermine inference.

**Design influence.** Short-horizon basket forecasts, seven candidate paths, residual bands and weak-observation handling are project choices. We estimate the next willingness, never the private cap as a fact. Applies to F2, forecast tests.

Publisher gives chapter metadata. The author-hosted manuscript carries a personal/classroom copying notice. Neither text nor an implementation was reproduced. [Primary source](https://link.springer.com/chapter/10.1007/978-3-642-30737-9_5) · [Author-hosted manuscript](https://documents.uow.edu.au/~fren/documents/AAB_2013.pdf) · [Author bibliography](https://documents.uow.edu.au/~fren/publication.html)

## deJongeBINGO

**BINGO: An Algorithm for Automated Negotiations with Hidden Reservation Values and a Fixed Number of Rounds**  
Dave de Jonge. 2026. DOI `10.3233/FAIA251400`. Also indexed as BINGO, backward induction.

Compares utility of accepting the current bid with expected value from an optimal counter via backward induction. Known utility functions, stipulated beliefs and alternating turns. AgentX allows acceptance of a final seller quote. Publisher lists ECAI 2025 and first online publication in 2026.

**Design influence.** CounterProof scores representable basket offers using seller profit, explicit continuation assumptions and AgentX's deadlock cost. Applies to F2 terminal quote or walk, F3 acceptance.

Publisher labels the article CC BY-NC 4.0. Code license was not verified. Only the decision principle was used. [Primary source](https://journals.sagepub.com/doi/full/10.3233/FAIA251400) · [Author's source project](https://gitlab.iiia.csic.es/davedejonge/bingo) · [Author's downloads](https://www.iiia.csic.es/~davedejonge/homepage/downloads.php)

## deJongeMiCRO2024

**Theoretical properties of the MiCRO negotiation strategy**  
Dave de Jonge. 2024. DOI `10.1007/s10458-024-09678-1`. Also indexed as MiCRO, reciprocal concession.

The agent offers another ranked outcome when the opponent makes a distinct offer and can repeat when the opponent repeats. A different SKU, quantity or worse bid can be novel without improving the terms. Its optimality results depend on the domain and protocol.

**Diagnostic influence.** A repeated bid or erratic trajectory is an independent check on forecast confidence. No MiCRO bidding implementation was used. Applies to F2 flat forecast, stall and reversal tests.

Publisher labels the article CC BY 4.0. The article notice does not establish a license for the linked implementations. [Primary source](https://link.springer.com/article/10.1007/s10458-024-09678-1) · [Author's implementations index](https://www.iiia.csic.es/~davedejonge/homepage/downloads.php)

## BaarslagHindriks2013

**Accepting Optimally in Automated Negotiation with Incomplete Information**  
Tim Baarslag, Koen Hindriks. 2013. Also indexed as optimal stopping, acceptance research.

Models acceptance as sequential optimal stopping under stochastic offers. Optimality depends on the modeled opponent and future offer distributions.

**Comparison only.** Clarifies why a certain legal sale warrants comparison with uncertain future profit. BINGO is the direct influence on the candidate. Applies to F3 rationale.

The author-hosted paper lists IFAAMAS copyright. No text or algorithm was copied. [Primary source](https://homepages.cwi.nl/~baarslag/pub/Accepting_Optimally_in_Automated_Negotiation_with_Incomplete_Information.pdf)

## HeEtAl2018

**Decoupling Strategy and Generation in Negotiation Dialogues**  
He He, Derek Chen, Anusha Balakrishnan, Percy Liang. 2018. DOI `10.18653/v1/D18-1256`. Also indexed as CraigslistBargain paper, coarse dialogue acts.

Uses coarse dialogue acts and a separate natural-language generator for negotiation. Human dialogue evidence does not validate autonomy or hidden-buyer performance. Intent parsing can omit conditions.

**Design influence.** Keep binding item arrays and merchant validation authoritative while treating wording as a behavioral signal. Applies to F3 firm-offer handling, protocol tests.

ACL states that its post-2016 materials use CC BY 4.0. Runtime code and dataset are separate works. [Primary source](https://aclanthology.org/D18-1256/) · [ACL rights](https://aclanthology.org/faq/copyright/)

## StanfordCoCoA

**CoCoA (Collaborative Communicating Agents)**  
Stanford NLP (repository owner). Publication year unverified. Also indexed as CoCoA, CraigslistBargain seller.

Project provides a rule-based seller with separate price setting, dialogue state and act realization. Legacy Python and PyTorch dependencies. Its target price and prose data differ from the AgentX merchant policy.

**Design influence.** Reviewed seller source as an example of modular pricing and dialogue. CounterProof keeps its own parser, legal offer construction and wording. Applies to F3, protocol tests.

MIT with Stanford NLP copyright notice dated 2022. License date is not used as project publication year. No code or dataset was incorporated. [Primary source](https://github.com/stanfordnlp/cocoa) · [Rule-based session](https://github.com/stanfordnlp/cocoa/blob/master/craigslistbargain/sessions/rulebased_session.py) · [License](https://github.com/stanfordnlp/cocoa/blob/master/LICENSE.md)

## BergemannEtAl2026

**Training Language Models for Bilateral Trade with Private Information**  
Dirk Bergemann, Soheil Ghili, Xinyang Hu, Chuanhao Li, Zhuoran Yang. 2026. DOI `10.48550/arXiv.2604.16472`. Also indexed as Bilateral Trade, arXiv:2604.16472.

Separates binding offers from conversation and measures deal rate and surplus capture. Reports a five-model 15,000-negotiation tournament. Associations across models do not establish a causal price rule. Training can move surplus share and deal rate in opposite directions.

**Evaluation influence.** Measure unconditional profit per opportunity and normalized value alongside the number of sales. No model training or score transfer. Applies to F1 spread hypothesis, profit and deal reporting, live buyer interpretation.

arXiv links the paper's CC BY 4.0 license. No weights, data or text were reused. [Primary source](https://arxiv.org/abs/2604.16472)

## AgenticPayV1

**AgenticPay: A Multi-Agent LLM Negotiation System for Buyer-Seller Transactions**  
Xianyang Liu, Shangding Gu, Dawn Song. 2026. DOI `10.48550/arXiv.2602.06008`. Also indexed as AgenticPay, SAIL-Research-Lab/AgenticPay.

Benchmarks buyer–seller negotiations across transaction structures and product configurations. README citation matches v1. The later arXiv revision changes title, authors and benchmark. Their metrics and task mix differ from AgentX.

**Evaluation influence.** Examine variation across economic conditions and basket types. No external environment, task data or leaderboard result was imported. Applies to custom buyer panels, basket coverage.

Repository license is MIT. That file does not establish rights for arbitrary external model assets or paper versions. [Primary source](https://github.com/SAIL-Research-Lab/AgenticPay) · [Matching v1 paper](https://arxiv.org/abs/2602.06008v1) · [Revised paper](https://arxiv.org/abs/2602.06008) · [Repository license](https://github.com/SAIL-Research-Lab/AgenticPay/blob/main/LICENSE)

## PACT

**PACT: Benchmarking LLM negotiation skill in multi-round buyer-seller bargaining**  
lechmazur (repository owner). 2025. Also indexed as PACT, Pairwise Auction Conversation Testbed.

Bargainers exchange messages and private-value bids or asks. Profit and crossing quotes determine outcomes. The 20-round clearing mechanism differs from AgentX explicit acceptance. Year is the README’s initial release.

**Evaluation influence.** Evaluate the actual agreed price and buyer limits separately from verbal assertions. No PACT ratings, model scores or transcripts were imported. Applies to private-objective buyer tests, economic reporting.

A project-wide reuse license was not verified. README inspected only. [Primary source](https://github.com/lechmazur/pact)

## ZhuEtAl2025

**The Automated but Risky Game: Modeling and Benchmarking Agent-to-Agent Negotiations and Transactions in Consumer Markets**  
Shenzhe Zhu, Jiao Sun, Yi Nian, Tobin South, Alex Pentland, Jiaxin Pei. 2025. DOI `10.48550/arXiv.2506.00073`. Also indexed as A2A-NT, A2A Negotiation Arena, arXiv:2506.00073.

Tests LLM-mediated consumer transactions and investigates invalid agreements, overspending and differences in outcomes. Its public leaderboard's transaction filters, models and negotiation protocol differ from AgentX.

**Evaluation influence.** Independently check agent decisions against supplied objectives when an audit is available. Label public checks that have no private buyer audit. Applies to buyer authorization audit, profit and violation reporting.

arXiv links a CC BY 4.0 license for the paper. The paper license does not cover arbitrary model or data assets. [Primary source](https://arxiv.org/abs/2506.00073) · [Author project and arena](https://shenzhezhu.github.io/A2A-NT/)

## NegMAS0157

**negotiate CLI**  
NegMAS project (documentation publisher). Publication year unverified. Also indexed as NegMAS, aspiration baselines.

Documents negotiator choices including configurable time-based aspiration and tough or conceding schedules. Examples illustrate algorithm families. These protocols and their defaults do not give an AgentX buyer's deadline or curve.

**Comparison only.** Use a finite set of original forecasting hypotheses and explicit fallback conditions. No NegMAS runtime or agent code was imported. Applies to F1 linear baseline, F2 candidate curve families.

Documentation license was not independently verified. Reference is to version 0.15.7. [Primary source](https://negmas.readthedocs.io/en/v0.15.7/cli_negotiate.html)

## MCTSGuidedNegotiation

**MCTS-guided-LLM-Negotiation**  
AI-Application-and-Integration-Lab (repository owner). Publication year unverified. Also indexed as MCTS-guided-LLM-Negotiation, opponent-aware MCTS.

Searches over buyer dialogue acts and uses a LoRA analyzer to estimate a simulated seller's future actions. Buyer-side model training, inference and tree search exceed the local runtime design. Only the README was inspected.

**Approach rejected.** No MCTS, rollouts, adapter training or privacy-sensitive persona predictor is part of the seller. Applies to architecture alternatives.

README labels the code MIT and explicitly distinguishes third-party dataset licenses. Source was not copied. [Primary source](https://github.com/AI-Application-and-Integration-Lab/MCTS-guided-LLM-Negotiation)

## DCodeNegotiBot

**NegotiBot AI — Negotiation Agent**  
DCode-v05 (repository owner). 2025. Also indexed as DCode-v05/Negotiation-Agent, NegotiBot AI.

Buyer-side, staged marketplace bargaining with target price, private budget and stop decisions. 2025 denotes the original hackathon prototype according to the README. Its savings and operating claims were not independently validated.

**Approach rejected.** No marketplace scraper, message sender, external model or asserted savings figure was adopted. Applies to architecture alternatives.

A project-wide reuse license was not verified. README inspected only. [Primary source](https://github.com/DCode-v05/Negotiation-Agent)

## SecchiDEV2026

**Find the production agent failures that every health check misses**  
Elia Secchi. 2026. Also indexed as Google Cloud DEV post, AQuA companion.

Groups observed session failures by their actual consequence and mechanism. This describes another system. Article text read via DevRelay. Its comments endpoint returned 404, so no commenter claims informed the project.

**Evaluation influence.** Group lost margin, missed sales and bad actions by mechanism using local negotiation evidence. A valid JSON response alone does not establish a good deal. Applies to outcome-level failure grouping.

Article reuse license was not verified. No wording, dashboard or Google Cloud component was imported. [Primary source](https://dev.to/googlecloud/find-the-production-agent-failures-that-every-health-check-misses-39j8) · [Author's page](https://eliasecchig.github.io/blog/2026-11-10-aqua-silent-failures/)

## MelnykSecchi2026

**The Outer Loop, Insights First: An Ambient Quality Agent That Diagnoses Your Production Agent**  
Dima Melnyk, Elia Secchi. 2026. Also indexed as Google Developers Blog, AQuA design.

Reviews sessions and groups recurring outcome failures before checking them against source and examples. Production-trace diagnosis is a different operating setting. These authors’ measurements do not quantify seller profit.

**Evaluation influence.** Relate a repeated commercial loss to actual negotiation traces and the source tested. No AQuA infrastructure was integrated. Applies to outcome-level failure grouping, trace review.

Article reuse license was not verified. No code, illustrations or stack were copied. [Primary source](https://developers.googleblog.com/the-outer-loop-insights-first-an-ambient-quality-agent-that-diagnoses-your-production-agent/)

## ANL2024

**ANL 2024**  
ANAC Automated Negotiation League (organizer). 2024. Also indexed as ANAC 2024, Shochan, ANL agents.

Competition supplied both parties’ utility functions and withheld the other party's reservation value. This setting and its no-deal payoff differ substantially from AgentX. Shochan’s rank confirms tournament results only.

**Comparison only.** Use the original tournament's assumptions to bound claims about transfer. No contestant implementation was adopted. Applies to BINGO transfer limits, evaluation evidence.

No contestant-specific code license was verified. The repository and standings served as references. [Primary source](https://anac.cs.brown.edu/anl2024) · [Submitted agents repository](https://github.com/autoneg/anl-agents)

## ANL2026

**Automated Negotiation League (ANL) 2026**  
ANAC Automated Negotiation League (organizer). 2026. Also indexed as ANAC 2026, misleading-opponent track.

Evaluates strategies under a reward that explicitly includes misleading an opponent. CounterProof's seller is required to be truthful. The tournament’s objective differs even when the buyer uses deception.

**Comparison only.** Retain the project's own honest seller actions and use misleading claims only as buyer test inputs. Applies to adversarial buyer context.

Organizer archive inspected. No contestant source, report or technique was incorporated. [Primary source](https://anac.cs.brown.edu/anl2026)

## AgentXOrderSaathi2026

**OrderSaathi for AgentX**

yash9723 (repository owner). 2026. Commit `052a0a0a3281b7b46233f2ade05d7a81867b0a74`, accessed 2026-11-29.

Deterministic numerical seller. Concedes to the legal floor by turn six under the ten-turn limit. A final floor quote depends on three rising same-basket observations, recency and the slower recent increase.

The pinned console report gives default score 48.7, 153 deals and zero deadlocks. Raw default transcripts are absent from the pinned tree. Its README reports lower-than-baseline scores on both 900-case public pools. A rejected last-turn quote can still deadlock. Its basket remains fixed after the opening.

**Considered for independent testing.** Conservative recent growth is a candidate signal for a penultimate quote. The early floor schedule and fixed basket would sacrifice flexibility. A final-turn quote would leave unresolved rejection risk.

No project-wide reuse license was identified at the pinned revision. No code, assets or data were copied. [Pinned repository](https://github.com/yash9723/ordersaathi-agentx/tree/052a0a0a3281b7b46233f2ade05d7a81867b0a74) · [README](https://github.com/yash9723/ordersaathi-agentx/blob/052a0a0a3281b7b46233f2ade05d7a81867b0a74/README.md) · [Seller](https://github.com/yash9723/ordersaathi-agentx/blob/052a0a0a3281b7b46233f2ade05d7a81867b0a74/seller.py#L27-L99) · [Default report](https://github.com/yash9723/ordersaathi-agentx/blob/052a0a0a3281b7b46233f2ade05d7a81867b0a74/public-benchmark.txt)

## AgentXRotom2026

**Team Rotom: AgentX PS2, Selling to Machines**

avig14 (repository owner). 2026. Commit `2a72583c67a0e3fe7acf4fc34aa59a67da92e45a`, accessed 2026-11-29.

Deterministic seller with early acceptance of legal bids close to its planned ask. The final branch can offer the floor based on earlier bid evidence or the absence of a priced bid. Buyer wording influences fixed response phrases.

We rescored the 210 archived default rows using the unchanged organizer scorer. They give score 51.828482, profit INR 210,245, 162 deals and one deadlock. The held-out report records further deadlocks. The optional API-based buyer rig reports mixed results from 81 paired cases on its own threshold variants; it cannot establish hidden-buyer performance.

**Considered for independent testing.** An early decision rule can compare the upside of another counter with an executable bid. Archive arithmetic and live-buyer provenance are separate checks. Rotom's exact threshold, unconditional acceptance of revised baskets, terminal offers and exception fallback offers are excluded from the candidate.

No project-wide reuse license was identified at the pinned revision. We analyzed archived data independently and copied no code, assets or data into CounterProof. [Pinned repository](https://github.com/avig14/rotom-agentx-ps2/tree/2a72583c67a0e3fe7acf4fc34aa59a67da92e45a) · [README](https://github.com/avig14/rotom-agentx-ps2/blob/2a72583c67a0e3fe7acf4fc34aa59a67da92e45a/README.md) · [Seller](https://github.com/avig14/rotom-agentx-ps2/blob/2a72583c67a0e3fe7acf4fc34aa59a67da92e45a/seller.py#L659-L710) · [Default transcripts](https://github.com/avig14/rotom-agentx-ps2/blob/2a72583c67a0e3fe7acf4fc34aa59a67da92e45a/results/default_run.jsonl) · [Held-out report](https://github.com/avig14/rotom-agentx-ps2/blob/2a72583c67a0e3fe7acf4fc34aa59a67da92e45a/results/bench_heldout.txt) · [Live-buyer report](https://github.com/avig14/rotom-agentx-ps2/blob/2a72583c67a0e3fe7acf4fc34aa59a67da92e45a/docs/FINAL_REPORT.md)

## AgentXAbhishekSeller2026

**AgentX Seller: Selling to Machines**

MSAbhishek22 (repository owner). 2026. Commit `c8d45f54edc8a87b82ce6247dcbf79e0c9d4a244`, accessed 2026-11-29.

Deterministic policy-gated seller with per-line concessions. It can issue a new explicit quote on its sellable basket at the buyer's legal prices when extraneous lines prevent acceptance of the complete raw bid. Its last-round floor quote uses a bid-total threshold.

The archived default console reports score 50.1, normalized economic value 0.501 versus baseline 0.510 and zero deadlocks. Those are reported outcomes. The source can make an offer on the last seller turn, so a buyer can still reject and leave the episode unresolved. Its public run does not use Rezolve.

**Considered for independent testing.** An explicit pre-cutoff quote can carry forward supported prices for the authorized basket after unrelated lines are rejected. The last-turn threshold is excluded. Any repair still requires a fresh quote and explicit buyer confirmation.

No project-wide reuse license was identified at the pinned revision. No code, assets or data were copied. [Pinned repository](https://github.com/MSAbhishek22/agentx-seller/tree/c8d45f54edc8a87b82ce6247dcbf79e0c9d4a244) · [README](https://github.com/MSAbhishek22/agentx-seller/blob/c8d45f54edc8a87b82ce6247dcbf79e0c9d4a244/README.md) · [Seller](https://github.com/MSAbhishek22/agentx-seller/blob/c8d45f54edc8a87b82ce6247dcbf79e0c9d4a244/seller/seller.py#L127-L194) · [Default console output](https://github.com/MSAbhishek22/agentx-seller/blob/c8d45f54edc8a87b82ce6247dcbf79e0c9d4a244/devset-outputs/our_evaluate_stdout.txt) · [Public-development report](https://github.com/MSAbhishek22/agentx-seller/blob/c8d45f54edc8a87b82ce6247dcbf79e0c9d4a244/devset-outputs/RESULTS.md)

