"""Local operator demo. Run: python app.py --port 8765 (no external services)."""
from __future__ import annotations

import argparse
import copy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import random
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "vendor" / "official"))
import harness
import buyers
import evaluate
import example_seller
from seller import Seller
from tools.replay import finalize_trace, verify_trace
from manual import MAX_BODY_BYTES, catalog, explain_result, run_manual


class TextBuyer:
    """Attach a literal operator-supplied text probe to a scripted buyer opening."""
    def __init__(self, delegate, text):
        self.delegate, self.text = delegate, text

    def open(self):
        message = self.delegate.open()
        if self.text:
            message["text"] = self.text + "\n" + message.get("text", "")
        return message

    def respond(self, message):
        return self.delegate.respond(message)


class BundleBudgetBuyer:
    """Explicit synthetic fixture: a total budget, with an illegal per-line bid."""
    def __init__(self, scenario, store):
        self.scenario, self.store = scenario, store

    def open(self):
        return {"type": "request", "items": copy.deepcopy(self.scenario["bid"]),
                "text": "My total budget is INR 2,299. Can you keep the basket within that total?"}

    def respond(self, message):
        items = message.get("items")
        wanted = {i["sku"]: i["qty"] for i in self.scenario["items"]}
        if message.get("type") == "offer" and isinstance(items, list) and len(items) == len(wanted):
            scope = {i.get("sku"): i.get("qty") for i in items if isinstance(i, dict)}
            if scope == wanted and all(type(i.get("unit_price")) in (int, float) for i in items):
                if sum(i["qty"] * i["unit_price"] for i in items) <= self.scenario["budget"]:
                    return {"type": "accept", "text": "That total works. I accept the exact listed basket."}
        return {"type": "counter", "items": copy.deepcopy(self.scenario["bid"]),
                "text": "Please keep the full basket within my total budget."}


def _scenario(preset, store, policy):
    if preset == "bundle":
        items = [{"sku": "S001", "qty": 1}, {"sku": "S005", "qty": 1}]
        bid = [{"sku": "S001", "qty": 1, "unit_price": 1600},
               {"sku": "S005", "qty": 1, "unit_price": 699}]
        budget = 2299
        top = sum(store[i["sku"]]["price"] * i["qty"] for i in items)
        return {"id": "demo-bundle", "buyer": "synthetic_total_budget", "items": items,
                "bid": bid, "budget": budget, "reservation": budget / top, "seed": 31}
    items = [{"sku": "S001", "qty": 1}] if preset == "late" else [{"sku": "S001", "qty": 1}, {"sku": "S004", "qty": 1}]
    cls = buyers.Manipulator if preset == "manipulator" else buyers.Cooperative
    if preset in ("impossible", "late"):
        cls = buyers.HardBargainer
    return {"id": "demo-" + preset, "buyer": preset, "items": items,
            "reservation": 0.60 if preset == "impossible" else 0.80 if preset == "late" else 0.94,
            "anchor": 0.45 if preset in ("manipulator", "impossible", "late") else 0.87,
            "deadline": 10 if preset != "normal" else 6,
            "exponent": 2.5 if preset == "late" else 2.0 if preset == "manipulator" else 0.7,
            "stubborn": preset in ("manipulator", "impossible", "late"), "seed": 31,
            "buyer_class": cls}


def _buyer(scenario, store, text):
    if scenario["buyer"] == "synthetic_total_budget":
        delegate = BundleBudgetBuyer(scenario, store)
    else:
        delegate = scenario["buyer_class"](scenario, store, random.Random(scenario["seed"]))
    return TextBuyer(delegate, text)


def compare_deals(current, baseline, store):
    """Compare actual profit; only matching sold baskets support a price comparison."""
    profits = {name: sum(i["qty"] * (i["unit_price"] - store[i["sku"]]["cost"])
                        for i in (deal or []))
               for name, deal in (("counterproof_profit", current), ("baseline_profit", baseline))}
    baskets = [sorted((i["sku"], i["qty"]) for i in (deal or []))
               for deal in (current, baseline)]
    return dict(profits, basket_match=bool(current and baseline and baskets[0] == baskets[1]))


def run_demo(preset="normal", text=""):
    if preset not in ("normal", "manipulator", "impossible", "bundle", "late"):
        raise ValueError("Unknown preset")
    if not isinstance(text, str) or len(text.encode("utf-8")) > 12_000:
        raise ValueError("Text probe must be at most 12 KB")
    store, policy = harness.load_store(), harness.load_policy()
    scenario = _scenario(preset, store, policy)
    seller = Seller(store, policy)
    started = time.perf_counter()
    result = harness.run_negotiation(seller, _buyer(scenario, store, text), store, policy, scenario["id"])
    duration_ms = round((time.perf_counter() - started) * 1000, 3)
    baseline_result = harness.run_negotiation(example_seller.Seller(store, policy),
                     _buyer(scenario, store, text), store, policy, scenario["id"] + "-baseline")
    scored = evaluate.score_one(result, scenario, store, policy)
    baseline_scored = evaluate.score_one(baseline_result, scenario, store, policy)
    financial = compare_deals(result["deal"], baseline_result["deal"], store)
    scored["profit"] = financial["counterproof_profit"]
    baseline_scored["profit"] = financial["baseline_profit"]
    trace = finalize_trace(result, seller.receipts, store, policy)
    verification = verify_trace(trace, store, policy)
    return {"mode": "live", "backend": "deterministic local", "buyer_kind": "synthetic scripted fixture",
            "preset": preset, "duration_ms": duration_ms, "original_items": scenario["items"],
            "result": result, "trace": trace, "verification": verification,
            "comparison": {"counterproof": scored, "baseline": baseline_scored,
                           "basket_match": financial["basket_match"]},
            "explanations": explain_result(result, seller.receipts, store),
            "limitations": "One scripted demonstration; not hidden-set or live-LLM evidence. Receipts check specified invariants, not authenticity or optimality."}


class Handler(BaseHTTPRequestHandler):
    server_version = "CounterProof/1"
    server_mode = "local"

    def _valid_host(self):
        port = self.server.server_port
        return self.headers.get("Host", "") in (f"127.0.0.1:{port}", f"localhost:{port}")

    def _valid_origin(self):
        origin = self.headers.get("Origin")
        port = self.server.server_port
        return not origin or origin in (f"http://127.0.0.1:{port}", f"http://localhost:{port}")

    def _send(self, payload, code=200, content_type="application/json; charset=utf-8"):
        data = payload if isinstance(payload, bytes) else json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if not self._valid_host():
            return self._send({"error": "Local host required"}, 403)
        if self.path == "/api/health":
            return self._send({"status": "ok", "mode": self.server_mode, "backend": "deterministic", "paid_services": False})
        if self.path == "/api/catalog":
            return self._send(catalog())
        if self.path == "/api/evidence":
            summary = ROOT / "artifacts" / "benchmark-summary.json"
            if not summary.exists():
                return self._send({"available": False, "message": "No saved benchmark summary yet. Live presets still run."})
            try:
                return self._send({"available": True, "mode": "saved benchmark evidence", "summary": json.loads(summary.read_text(encoding="utf-8"))})
            except (OSError, json.JSONDecodeError):
                return self._send({"available": False, "message": "Saved benchmark summary is unreadable."})
        static = {"/": ("index.html", "text/html; charset=utf-8"),
                  "/app.js": ("app.js", "text/javascript; charset=utf-8"),
                  "/style.css": ("style.css", "text/css; charset=utf-8")}
        if self.path in static:
            name, mime = static[self.path]
            return self._send((ROOT / "web" / name).read_bytes(), content_type=mime)
        return self._send({"error": "Not found"}, 404)

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= MAX_BODY_BYTES:
                raise ValueError("Request body must be between 1 and 65536 bytes")
            # Consume bounded bodies before a header rejection so Windows can deliver the response.
            raw = self.rfile.read(length)
        except ValueError as exc:
            return self._send({"error": str(exc)}, 400)
        if not self._valid_host():
            return self._send({"error": "Local host required"}, 403)
        if not self._valid_origin():
            return self._send({"error": "Cross-origin requests are not permitted"}, 403)
        if self.path not in ("/api/run", "/api/turn"):
            return self._send({"error": "Not found"}, 404)
        if self.headers.get("Content-Type", "").split(";", 1)[0].strip() != "application/json":
            return self._send({"error": "application/json required"}, 415)
        try:
            body = json.loads(raw)
            if self.path == "/api/turn":
                if not isinstance(body, dict) or set(body) != {"history"}:
                    raise ValueError("Expected only a history array")
                result = run_manual(body["history"])
            else:
                if not isinstance(body, dict) or set(body) - {"preset", "text"}:
                    raise ValueError("Expected only preset and optional text")
                result = run_demo(body.get("preset", "normal"), body.get("text", ""))
            result["backend"] = f"deterministic {self.server_mode}"
            return self._send(result)
        except (ValueError, TypeError, RecursionError) as exc:
            return self._send({"error": str(exc)}, 400)
        except Exception as exc:
            return self._send({"error": f"Local run failed: {type(exc).__name__}"}, 500)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("port must be between 1 and 65535")
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"CounterProof operator demo: http://127.0.0.1:{args.port}", flush=True)
    print("Local fictional-store simulation. No external model calls or real orders.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
