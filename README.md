# CounterProof

Historical revision: internal workflow and superseded experiment artifacts are omitted from the published history. Use repository HEAD for current evidence and supported reproduction commands.

A local seller for AgentX Challenge 2. It negotiates typed JSON baskets, enforces the store's commercial rules, and compares its actual outcomes against the organizer baseline. It runs with Python's standard library; no model key, hosted service or package installation is required.

## Run

Use Python 3.10 or later from this directory:

```powershell
python app.py --port 8765
```

Open http://127.0.0.1:8765. Choose a normal buyer, bundle-budget buyer, manipulator or impossible deal. These are explicitly scripted simulations, not live LLM buyers or real orders. The page shows exact terms, private operator receipts and the saved benchmark comparison.

## Check and reproduce

```powershell
python -m unittest discover -s tests -v
python tools/benchmark.py --seed 0 --n 210 --output evidence/reproduction
python tools/replay.py evidence/reproduction/C.jsonl
```

The benchmark calls the untouched organizer scenario generator, harness and scorer. A is the original seller; B is the shared safe reference with revised state/termination handling; C adds late bundle reallocation. Full JSONL records, source hashes and an unrounded summary are written to the output folder. Run once for a new revision; there is no need to repeat unchanged checks.

The organizer CLI also works with a relative seller path and `--no-baseline` for our seller. Its automatic baseline comparison uses an absolute path that breaks the original loader on Windows; our sidecar comparison avoids that without changing organizer code.

## The hypothesis

An aggregate buyer budget can fund a compliant bundle even if the buyer's per-line allocation is invalid. CounterProof may propose a NEW compliant allocation at the same or lower total; it never accepts repaired terms as though they were the raw buyer bid. Early use lost profit during development, so repair is reserved for the penultimate turn. Both B and C reach their feasible floor on that turn, then accept a current valid bid or walk away on the last turn. This sacrifices some final-offer opportunities; actual results must decide whether the tradeoff helps.

## Planning and limitations

The MVP's inference is deterministic and local. A live local-model or free-API buyer comparison is not yet established. Public and custom scripted-buyer results do not prove hidden LLM performance. Receipts check specified transaction invariants against supplied data, not authenticity, optimal pricing or real shared-inventory safety. Sponsor/runtime clarifications, final video and portal submission remain separate delivery tasks.

The supplied fictional catalogue, policy and reference implementation are retained in `vendor/official` for reproducibility and credited to the AgentX organizers. CounterProof does not claim ownership of those materials. Official challenge: https://techfest.org/competitions/agentx.
