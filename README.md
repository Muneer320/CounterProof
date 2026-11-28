# CounterProof

I built CounterProof for **AgentX Challenge 2: Selling to Machines**. My seller negotiates prices and bundles with buyer agents while enforcing the store's stock, discount and margin rules. It runs locally with Python 3.10+ and the standard library: no installation, model download or API key.

**On 1,050 fresh matched public scenarios, I earned INR 76,928 more profit (+7.369%) and closed 15 additional deals against the organizer baseline.**

## Run

```sh
python app.py --port 8765
```

Open http://127.0.0.1:8765 to try five scripted negotiations and inspect the agreed terms and receipt checks. The demo uses a fictional store; it places no real orders.

For the challenge evaluator, load **`seller.py:Seller`**. I implement the required interface:

```python
from seller import Seller

seller = Seller(store, policy)
seller.start("negotiation-id")
reply = seller.respond(buyer_message)
```

## Results

I measured the following results on **1,050 matched public scenarios** from seeds `1031, 1423, 2053, 2741, 3469`, with the seller fixed before evaluation:

| Measure | Organizer baseline | CounterProof |
|---|---:|---:|
| Store profit, INR | 1,043,959 | **1,120,887** |
| Organizer score | 45.551 | **51.878** |
| Deals | 758 | **773** |
| Deadlocks | 117 | **0** |
| Policy / truth violations | 0 / 0 | **0 / 0** |

I gained **7.369% profit**, including **8.765% against the scripted manipulator**. Better prices on 758 shared orders contributed INR 64,273; 15 additional sales contributed INR 12,655. These are local scripted-buyer results. I have not measured hidden leaderboard performance. The latest strategy also regressed on some custom buyer cases, so I do not assume universal gains.

### Score context

I use the fresh validation panel for the headline comparison. These scores describe different scenario sets:

| Run | Negotiations | My score | Purpose |
|---|---:|---:|---|
| Development | 1,470 | **53.342** | Strategy selection across seven development-used seeds |
| Fresh validation | 1,050 | **51.878** | Five new seeds; baseline **45.551** on the same scenarios |
| Organizer default | 210 | **54.747** | Required public output; seed 0 also informed development |

I compare sellers within the same scenario set. The 53.342 and 51.878 figures are separate measurements, rather than a before/after comparison. On the fresh panel, my previous strategy scored **51.179**; the current strategy scores **51.878** and earns **1.231% more profit** on those same scenarios.

I include the required [default console output](evidence/default-run.txt) and [210 public transcripts](evidence/default-run.jsonl). This development-used seed scored **54.7**, with 162 deals and no observed violations or deadlocks. I can reproduce paired runs without modifying the organizer's scorer:

```sh
python tools/evaluate.py --seed 0 --n 210
python tools/evaluate.py --seed 1031 --n 210 --log evidence/reproduction.jsonl
python -m unittest discover -s tests -v
```

I can also run the organizer's CLI directly:

```sh
cd vendor/official
python evaluate.py --seller ../../seller.py --no-baseline --log ../../evidence/reproduction-default.jsonl
```

## Design

I keep the implementation in four modules:

| File | Purpose |
|---|---|
| [`counterproof/negotiation.py`](counterproof/negotiation.py) | Active pricing strategy: bounded probes, repeated-budget recovery and final quotes |
| [`counterproof/protocol.py`](counterproof/protocol.py) | Message handling, exact acceptance, scope changes, allocation and receipts |
| [`counterproof/policy.py`](counterproof/policy.py) | Decimal price floors, stock and commercial validation |
| [`counterproof/opponent.py`](counterproof/opponent.py) | Forecasts from observable same-basket bids |

I accept only the exact current legal bid. When an otherwise affordable bundle contains an illegal line price, I propose a new legal allocation for the buyer to accept. Near the deadline, I reduce a forecast-based quote to allow for uncertainty. **A rejected final quote can still deadlock**; zero observed deadlocks is not a guarantee. My independent [replay checker](tools/replay.py) validates recorded terms and terminal outcomes without importing the seller's policy code.

I include a short [architecture note](docs/ARCHITECTURE.md) and [submission abstract](docs/ABSTRACT.md). My demonstrated 210-negotiation run costs **INR 0 in external inference, API and hosting fees** on an existing computer; this excludes hardware, electricity and development time.

## Credits


Muneer Alam · [AgentX competition](https://techfest.org/competitions/agentx)
