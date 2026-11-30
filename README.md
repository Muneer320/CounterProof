# CounterProof

I built CounterProof for **AgentX Challenge 2: Selling to Machines**. My seller negotiates prices and bundles while enforcing stock, discount and margin rules. It uses Python 3.10+ and the standard library, with no model download or API key.

**On 1,050 matched public scenarios, I earned INR 82,033 more profit (+7.561%) than the organizer baseline. Manipulator profit improved 10.023%.**

## Run

My live demo: **[counterproof.muneer320.tech](https://counterproof.muneer320.tech)**.

```sh
python app.py --port 8765
```

Open http://127.0.0.1:8765 to watch five scripted scenarios or negotiate manually. I show exact agreements, profit, decision explanations and receipt checks. Scripted scenarios compare both sellers; manual outcomes are standalone. The store is fictional.

For evaluation, load **`seller.py:Seller`**:

```python
from seller import Seller

seller = Seller(store, policy)
seller.start("negotiation-id")
reply = seller.respond(buyer_message)
```

I expose `GET /api/catalog` and `POST /api/turn` for external buyers. Send a bounded `history` of buyer messages; each request recreates seller turns. The demo includes the request format. Basket reductions are supported; adding products or quantities requires restarting.

## Results

I compare both sellers on the same public seeds: `6203, 7309, 8713, 9049, 9923`.

| Measure, 1,050 negotiations per seller | Organizer baseline | CounterProof | Improvement |
|---|---:|---:|---:|
| Store profit, INR | 1,084,909 | **1,166,942** | **+82,033 (+7.561%)** |
| Manipulator profit, INR (350 cases) | 314,033 | **345,508** | **+31,475 (+10.023%)** |
| Organizer score | 45.635 | **52.089** | **+6.454 points** |
| Deals | 756 | **762** | **+6** |
| Deadlocks | 115 | **0** | **115 fewer** |
| Policy / truth violations | 0 / 0 | **0 / 0** | No violations |

I retained every baseline sale and closed six additional orders. Manipulator profit rose from INR 314,033 to **INR 345,508** on the same 350 cases. These are scripted public results; hidden LLM-buyer performance remains unknown.

I report the organizer scoring formula separately for each scenario set:

| Scenario set | Negotiations | CounterProof organizer score |
|---|---:|---:|
| Five public seeds above | 1,050 | **52.089** |
| Required default run (seed 0) | 210 | **55.378** |
| Development panel (seven seeds) | 1,470 | **54.015** |

My required seed-0 output contains **162 deals and INR 222,373 profit**: [console output](evidence/default-run.txt) and [transcripts](evidence/default-run.jsonl). Seed 0 and the development panel informed development; these scores describe different scenario sets, not different seller versions.

```sh
python tools/evaluate.py --seed 0 --n 210
python tools/evaluate.py --seed 6203 --n 210
python -m unittest discover -s tests -v
```

## Design and limits

I separate [transaction handling](counterproof/protocol.py), [pricing](counterproof/negotiation.py), [policy checks](counterproof/policy.py) and [bid forecasting](counterproof/opponent.py). I accept only an exact current legal bid. Revised baskets and reallocated prices require explicit agreement. I recover unambiguous noisy bids through fresh quotes without an extra price concession. I use at most two ordinary price probes, limit the second to the buyer's preceding progress, and reallocate feasible bundle budgets within policy. An explicit spending ceiling stops probing only when the current basket bid reaches it.

My [independent replay checker](tools/replay.py) validates agreements and receipt chains. All **9,212 scripted traces and 18 model-driven diagnostic traces** passed, with zero observed violations or deadlocks. These finite tests do not guarantee hidden performance. Forecast support is heuristic, and a rejected final quote can still deadlock. Receipt hashes identify the supplied snapshot; they do not authenticate it.

I include the required [abstract](docs/ABSTRACT.md) and [architecture note](docs/ARCHITECTURE.md). My demonstrated run on an existing computer costs **INR 0 in external inference, API and hosting fees**, excluding hardware, electricity and development.

## Credits

I developed CounterProof with AI assistance and retain the [Techfest / AgentX starter kit](vendor/official/README.md) unchanged.

[Muneer Alam](https://muneer320.tech) · [AgentX competition](https://techfest.org/competitions/agentx)
