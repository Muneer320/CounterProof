# CounterProof

I built CounterProof for **AgentX Challenge 2: Selling to Machines**. My seller negotiates prices and bundles while enforcing stock, discount and margin rules. It runs locally with Python 3.10+ and the standard library: no installation, model download or API key.

**On 1,050 matched public scenarios, I earned INR 78,998 more profit (+7.282%) than the organizer baseline. Manipulator profit improved 9.737%.**

## Run

I host the interactive demo at **[counterproof.muneer320.tech](https://counterproof.muneer320.tech)**.

```sh
python app.py --port 8765
```

Open http://127.0.0.1:8765 to negotiate manually or try five scripted buyers. I show exact agreements, post-run profit and decision explanations, and independent receipt checks. Scripted scenarios compare both sellers; manual outcomes are standalone. The store is fictional; no real orders occur.

I expose the same stateless buyer interface at `GET /api/catalog` and `POST /api/turn`. Send a bounded `history` of buyer messages; the server recreates seller turns. The demo includes a request example and supported actions. Basket reductions are supported during a negotiation; adding products or quantities requires a restart.

For evaluation, load **`seller.py:Seller`**:

```python
from seller import Seller

seller = Seller(store, policy)
seller.start("negotiation-id")
reply = seller.respond(buyer_message)
```

## Results

I reproduce the public comparison on seeds `6203, 7309, 8713, 9049, 9923`.

| Measure, 1,050 negotiations per seller | Organizer baseline | CounterProof |
|---|---:|---:|
| Store profit, INR | 1,084,909 | **1,163,907** |
| Organizer score | 45.635 | **51.982** |
| Deals | 756 | **762** |
| Deadlocks | 115 | **0** |
| Policy / truth violations | 0 / 0 | **0 / 0** |

I retained every public baseline sale and closed six additional orders. Manipulator profit rose from INR 314,033 to **INR 344,609** on the same 350 cases.

I cap the second price probe in proportion to the buyer's preceding price increase. On a separate **1,270-case confirmation mixture**, fixed after selecting this rule, I earned **INR 31,661 more (+1.720%)** than my previous seller and recovered **18 sales without losing a previous sale**. The mixture contains 630 public, 320 economic, 160 generalization and 160 frontier cases from known scripted buyer families. Economic-panel profit improved **12.643%** against my previous seller and **9.948%** against baseline.

This is a trade-off: my previous v5 seller earned INR 1,166,527 and scored 52.114 on the 1,050 public cases. The current seller gives back **0.225% public profit**, entirely cooperative prices, to improve short-window conversion. Public manipulator and hard-bargainer results are unchanged. These panels do not establish the hidden buyer mixture. My recorded video shows the earlier v5 benchmark snapshot.

I also compared v5 and v6 against 26 valid buyer profiles using independent LLM agents that chose each next message from the seller reply. On those 26 profiles, v6 scored **61.662** versus v5's **61.751**, with 23 deals each. My current spending-limit fix tied v6 on six separate fresh profiles. On six targeted regression profiles, it recovered one bundle sale worth **INR 1,710 profit**, with no lost sales; score rose from **62.691 to 74.546**. The targeted set includes fake-budget and ordinary-buyer controls. These small diagnostic cohorts do not estimate hidden-test performance.

### Score context

I compare sellers within the same scenario set:

| Run | Negotiations | My score | Purpose |
|---|---:|---:|---|
| Development | 1,470 | **53.903** | Seven development-used seeds |
| Public reproduction | 1,050 | **51.982** | Same five public seeds; baseline **45.635** |
| Organizer default | 210 | **55.276** | Required output; seed 0 informed development |

I include the required [default console output](evidence/default-run.txt) and [public transcripts](evidence/default-run.jsonl): 162 deals, INR 221,907 profit, zero observed violations or deadlocks. I reproduce comparisons with the unchanged organizer scorer:

```sh
python tools/evaluate.py --seed 0 --n 210
python tools/evaluate.py --seed 6203 --n 210 --log evidence/reproduction.jsonl
python -m unittest discover -s tests -v
```

## Design and limits

I separate [pricing](counterproof/negotiation.py), [transaction handling](counterproof/protocol.py), [policy checks](counterproof/policy.py), and [bid forecasting](counterproof/opponent.py).

I accept only an exact current legal bid. Revised baskets and reallocated prices need explicit agreement. An explicit spending ceiling stops ordinary probing only when the current basket bid reaches it. A firm, feasible bundle total can support a new legal allocation; a higher disclosed ceiling does not make a lower bid final. I use at most two ordinary price probes, retain deferred concessions while bids accelerate, and catch up when progress stalls or urgency appears. A separately gated final counter to a legal bid keeps a forecast reserve, caps every line at its preceding ask, and must beat certain acceptance in modeled score.

My [replay checker](tools/replay.py) independently validates transaction terms. All **3,380** current scripted traces and the **12** current model-driven diagnostic traces passed, with zero observed violations or deadlocks. I used frozen buyer needs, budgets and deadlines with anonymously labelled sellers; each LLM selected its follow-up turns. One inconsistent development profile was excluded across every seller. Forecast support is heuristic, final quotes can be rejected, and hidden performance remains unknown.

I include a short [architecture note](docs/ARCHITECTURE.md) and [abstract](docs/ABSTRACT.md). My demonstrated run on an existing computer costs **INR 0 in external inference, API and hosting fees**, excluding hardware, electricity and development.

## Credits

I developed CounterProof with AI assistance and retain the [Techfest / AgentX starter kit](vendor/official/README.md) unchanged.

[Muneer Alam](https://muneer320.tech) · [AgentX competition](https://techfest.org/competitions/agentx)
