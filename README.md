# CounterProof

I built CounterProof for **AgentX Challenge 2: Selling to Machines**. My seller negotiates prices and bundles while enforcing stock, discount and margin rules. It runs locally with Python 3.10+ and the standard library: no installation, model download or API key.

**On 1,050 fresh matched public scenarios, I earned INR 81,618 more profit (+7.523%) than the organizer baseline. Manipulator profit improved 9.737%.**

## Run

I host the interactive demo at **[counterproof.muneer320.tech](https://counterproof.muneer320.tech)**.

```sh
python app.py --port 8765
```

Open http://127.0.0.1:8765 to negotiate manually or try five scripted buyers. I show exact agreements, post-run profit and decision explanations, and independent receipt checks. Scripted scenarios compare both sellers; manual outcomes are standalone. The store is fictional; no real orders occur.

I expose the same stateless buyer interface at GET /api/catalog and POST /api/turn. Send a bounded history of buyer messages; the server recreates seller turns. The demo includes a request example and supported actions. Basket reductions are supported during a negotiation; adding products or quantities requires a restart.

For evaluation, load **`seller.py:Seller`**:

```python
from seller import Seller

seller = Seller(store, policy)
seller.start("negotiation-id")
reply = seller.respond(buyer_message)
```

## Results

I fixed the seller before generating five new public seeds: `6203, 7309, 8713, 9049, 9923`.

| Measure, 1,050 negotiations per seller | Organizer baseline | CounterProof |
|---|---:|---:|
| Store profit, INR | 1,084,909 | **1,166,527** |
| Organizer score | 45.635 | **52.114** |
| Deals | 756 | **762** |
| Deadlocks | 115 | **0** |
| Policy / truth violations | 0 / 0 | **0 / 0** |

I earned INR 80,026 more on 756 shared orders and INR 1,592 from six additional sales, with no lost baseline sale on this public panel. Against my previous seller on the same scenarios, I earned **INR 21,088 more (+1.841%)** on the same 762 orders; score improved from **51.393 to 52.114**. Manipulator profit rose from INR 314,033 to **INR 344,609**, also **2.244% above my previous seller**.

### Score context

I compare sellers within the same scenario set; these three scores measure different cases:

| Run | Negotiations | My score | Purpose |
|---|---:|---:|---|
| Development | 1,470 | **54.045** | Seven development-used seeds; strategy selection |
| Fresh validation | 1,050 | **52.114** | Five new seeds; baseline **45.635** on the same cases |
| Organizer default | 210 | **55.438** | Required output; seed 0 also informed development |

I include the required [default console output](evidence/default-run.txt) and [public transcripts](evidence/default-run.jsonl): 162 deals, INR 222,552 profit, zero observed violations or deadlocks. I reproduce comparisons with the unchanged organizer scorer:

```sh
python tools/evaluate.py --seed 0 --n 210
python tools/evaluate.py --seed 6203 --n 210 --log evidence/reproduction.jsonl
python -m unittest discover -s tests -v
```

I can also run the supplied CLI directly:

```sh
cd vendor/official
python evaluate.py --seller ../../seller.py --no-baseline --log ../../evidence/reproduction-default.jsonl
```

## Design and limits

I separate [pricing](counterproof/negotiation.py), [transaction handling](counterproof/protocol.py), [policy checks](counterproof/policy.py), and [bid forecasting](counterproof/opponent.py).

I accept only an exact current legal bid. I require explicit acceptance of revised baskets and reallocated prices. I permit up to two ordinary price probes. When bids accelerate below the legal floor, I can defer a concession and catch up if progress stalls or urgency appears. A separately gated final quote retains a forecast reserve, caps every line at its preceding ask, and must beat certain acceptance in modeled score.

My [replay checker](tools/replay.py) independently validates transaction terms. All **1,530** selected-seller traces across eight public/custom panels passed, with zero observed violations, crashes or deadlocks. The custom economic panel still earned **2.699% less than baseline**. Eight exploratory model-buyer regression conversations passed their checks; they did not exercise the new pricing mechanisms. Forecast support is a heuristic, final quotes can be rejected, and hidden performance remains unknown.

I include a short [architecture note](docs/ARCHITECTURE.md) and [abstract](docs/ABSTRACT.md). On an existing computer, my demonstrated run costs **INR 0 in external inference, API and hosting fees**, excluding hardware, electricity and development.

## Credits

I developed CounterProof with AI assistance and retain the [Techfest / AgentX starter kit](vendor/official/README.md) unchanged.

Muneer Alam · [AgentX competition](https://techfest.org/competitions/agentx)
