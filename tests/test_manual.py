"""I check exact manual agreements, bounded replay and local/hosted API parity."""
from copy import deepcopy
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import importlib.util
import json
from pathlib import Path
import threading
import unittest

from app import Handler, run_demo
from manual import catalog, run_manual

ROOT = Path(__file__).resolve().parents[1]


def request(items=None, text=""):
    return {"type": "request", "items": items or [{"sku": "S001", "qty": 1, "unit_price": 1200}], "text": text}


def scripted_history(preset):
    return [{key: value for key, value in message.items() if key not in ("from", "round")}
            for message in run_demo(preset)["result"]["transcript"] if message["from"] == "buyer"]


class ManualContracts(unittest.TestCase):
    def test_idle_reset_and_catalog_do_not_expose_owner_economics(self):
        data = run_manual([])
        self.assertEqual((data["status"], data["rounds_used"], data["offer"]), ("idle", 0, None))
        self.assertIsNone(data["profit"])
        self.assertEqual(data["explanations"], [])
        self.assertEqual(data["verification"]["status"], "pending")
        public = catalog()
        self.assertEqual(public["max_rounds"], 10)
        self.assertTrue(public["items"])
        for item in public["items"]:
            self.assertEqual(set(item), {"sku", "name", "category", "brand", "price", "stock"})

    def test_active_turn_pauses_and_does_not_claim_terminal_verification(self):
        history = [request()]
        original = deepcopy(history)
        data = run_manual(history)
        self.assertEqual(history, original)
        self.assertEqual(data["status"], "active")
        self.assertEqual([m["from"] for m in data["transcript"]], ["buyer", "seller"])
        self.assertEqual(data["offer"]["items"], [{"sku": "S001", "qty": 1, "unit_price": 2299}])
        self.assertTrue(data["can_accept"])
        self.assertIsNone(data["trace"])
        self.assertIsNone(data["profit"])
        self.assertEqual(data["explanations"], [])
        self.assertEqual(data["verification"]["status"], "pending")

    def test_buyer_acceptance_binds_exact_recomputed_quote(self):
        history = [request()]
        quoted = run_manual(history)["offer"]["items"]
        data = run_manual(history + [{"type": "accept"}])
        self.assertEqual(data["status"], "complete")
        self.assertEqual(data["deal"], quoted)
        self.assertEqual(data["profit"], 1456)
        self.assertEqual(data["verification"]["status"], "passed")
        self.assertFalse(data["can_accept"])
        self.assertTrue(data["explanations"])

    def test_seller_accepts_exact_firm_legal_opening_bid(self):
        data = run_manual([request([{"sku": "S001", "qty": 1, "unit_price": 1900}], "My firm final offer.")])
        self.assertEqual(data["deal"], [{"sku": "S001", "qty": 1, "unit_price": 1900}])
        self.assertEqual(data["transcript"][-1]["type"], "accept")
        self.assertEqual(data["verification"]["status"], "passed")
        self.assertEqual(data["explanations"][0]["reason"], "valid_current_bid")

    def test_quote_only_opening_and_repeated_replay_preserve_terms(self):
        history = [request([{"sku": "S001", "qty": 1}])]
        first, second = run_manual(history), run_manual(history)
        self.assertEqual(first["transcript"], second["transcript"])
        self.assertEqual(first["offer"], second["offer"])

    def test_revised_basket_needs_new_explicit_agreement(self):
        history = [request([{"sku": "S001", "qty": 1, "unit_price": 1200},
                            {"sku": "S004", "qty": 1, "unit_price": 500}]),
                   {"type": "counter", "items": [{"sku": "S001", "qty": 1, "unit_price": 1500}],
                    "text": "Remove the cap; keep only the wallet."}]
        initial = history[:1]
        for items in (initial[0]["items"] + [{"sku": "S005", "qty": 1, "unit_price": 500}],
                      [dict(initial[0]["items"][0], qty=2), initial[0]["items"][1]]):
            unsupported = run_manual(initial + [{"type": "counter", "items": items}])
            self.assertEqual({item["sku"]: item["qty"] for item in unsupported["offer"]["items"]},
                             {"S001": 1, "S004": 1})
        data = run_manual(history)
        self.assertEqual(data["status"], "active")
        self.assertEqual({item["sku"] for item in data["offer"]["items"]}, {"S001"})
        final = run_manual(history + [{"type": "accept"}])
        self.assertEqual(final["deal"], data["offer"]["items"])
        self.assertEqual(final["verification"]["status"], "passed")

    def test_walk_away_and_fresh_restart_do_not_share_state(self):
        final = run_manual([request(), {"type": "walk_away"}])
        self.assertEqual(final["result"]["ended"], "buyer_walked")
        self.assertEqual(final["profit"], 0)
        self.assertEqual(final["verification"]["status"], "passed")
        self.assertEqual(run_manual([])["rounds_used"], 0)
        self.assertEqual(run_manual([request()])["offer"]["items"][0]["unit_price"], 2299)

    def test_unavailable_opening_ends_without_a_sale(self):
        data = run_manual([request([{"sku": "S002", "qty": 1, "unit_price": 899}])])
        self.assertEqual(data["result"]["ended"], "seller_walked")
        self.assertEqual(data["profit"], 0)
        self.assertEqual(data["verification"]["status"], "passed")

    def test_all_five_scripted_buyer_histories_match_the_official_harness(self):
        for preset in ("normal", "late", "bundle", "manipulator", "impossible"):
            with self.subTest(preset=preset):
                official = run_demo(preset)["result"]
                manual = run_manual(scripted_history(preset))
                for key in ("transcript", "ended", "deal", "rounds", "violations"):
                    self.assertEqual(manual["result"][key], official[key])
                self.assertEqual(manual["verification"]["status"], "passed")

    def test_final_quote_still_allows_the_eleventh_buyer_response(self):
        history = scripted_history("late")
        self.assertEqual(len(history), 11)
        active = run_manual(history[:-1])
        self.assertEqual(active["status"], "active")
        self.assertEqual(active["rounds_used"], 10)
        self.assertTrue(active["final_response_only"])
        self.assertTrue(active["can_accept"])
        final = run_manual(history)
        self.assertEqual(final["result"]["ended"], "deal")
        self.assertEqual(final["deal"], active["offer"]["items"])
        self.assertEqual(final["verification"]["status"], "passed")
        final = run_manual(history[:-1] + [{"type": "walk_away"}])
        self.assertEqual(final["result"]["ended"], "buyer_walked")

    def test_final_counter_records_the_official_deadlock_instead_of_faking_a_deal(self):
        history = scripted_history("late")
        data = run_manual(history[:-1] + [dict(history[-2], type="counter")])
        self.assertEqual(data["result"]["ended"], "deadlock")
        self.assertEqual(data["profit"], 0)
        self.assertEqual(data["verification"]["status"], "passed")

    def test_bundle_reallocation_explanation_comes_from_the_actual_receipt(self):
        data = run_manual(scripted_history("bundle"))
        self.assertIn("repeated_total_bundle_quote", [card["reason"] for card in data["explanations"]])
        self.assertEqual(data["profit"], 1214)
        self.assertTrue(all(set(card) == {"round", "title", "detail", "reason"} for card in data["explanations"]))

    def test_client_cannot_bind_forged_acceptance_prices_or_supply_seller_state(self):
        for action in ({"type": "accept", "items": [{"sku": "S001", "qty": 1, "unit_price": 1}]},
                       {"type": "accept", "round": 2}, {"type": "accept", "offer": []},
                       {"type": "offer", "items": [{"sku": "S001", "qty": 1, "unit_price": 1}]}):
            with self.subTest(action=action), self.assertRaises(ValueError):
                run_manual([request(), action])

    def test_actions_after_any_terminal_outcome_are_rejected(self):
        legal = request([{"sku": "S001", "qty": 1, "unit_price": 1900}], "My firm final offer.")
        for history in ([legal, {"type": "walk_away"}],
                        [request(), {"type": "accept"}, {"type": "walk_away"}],
                        [request(), {"type": "walk_away"}, request()]):
            with self.subTest(history=history), self.assertRaises(ValueError):
                run_manual(history)

    def test_malformed_and_oversized_history_is_rejected(self):
        malformed = [None, {}, "x", [request()] * 12, [{"type": "accept"}],
                     [request(text="a" * 4097)], [request(text=True)],
                     [request([{"sku": "S001", "qty": True}])],
                     [request([{"sku": "S001", "qty": 0}])],
                     [request([{"sku": "missing", "qty": 1}])],
                     [request([{"sku": "S001", "qty": 1}] * 2)],
                     [request([{"sku": "S001", "qty": 1, "unit_price": float("nan")}])],
                     [request([{"sku": "S001", "qty": 1, "unit_price": float("inf")}])],
                     [request([{"sku": "S001", "qty": 1, "unit_price": True}])],
                     [request([{"sku": "S001", "qty": 1, "unit_price": -1}])],
                     [request([{"sku": "S001", "qty": 1, "unit_price": 10**1000}])],
                     [request([{"sku": "S001", "qty": 1, "unit_price": 1200}, {"sku": "S004", "qty": 1}])],
                     [{"type": "counter", "items": [{"sku": "S001", "qty": 1}]}]]
        for history in malformed:
            with self.subTest(history=repr(history)[:100]), self.assertRaises(ValueError):
                run_manual(history)


class ManualHTTPContracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("hosted_manual", ROOT / "api/index.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        cls.servers = []
        for handler in (Handler, module.handler):
            class Quiet(handler):
                def log_message(self, *_):
                    pass
            server = ThreadingHTTPServer(("127.0.0.1", 0), Quiet)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            cls.servers.append(server)

    @classmethod
    def tearDownClass(cls):
        for server in cls.servers:
            server.shutdown()
            server.server_close()

    def _send(self, index, path, body=None, origin=None):
        server = self.servers[index]
        host = f"127.0.0.1:{server.server_port}" if index == 0 else "counterproof.muneer320.tech"
        if index:
            path = "/api/index?endpoint=" + path.rsplit("/", 1)[-1]
        headers = {"Host": host, "Content-Type": "application/json"}
        if origin:
            headers["Origin"] = origin
        connection = HTTPConnection("127.0.0.1", server.server_port, timeout=5)
        connection.request("GET" if body is None else "POST", path, body, headers)
        response = connection.getresponse()
        result = response.status, json.loads(response.read())
        connection.close()
        return result

    def test_local_and_hosted_catalog_and_turn_routes_match(self):
        expected = None
        for index in range(2):
            self.assertEqual(self._send(index, "/api/catalog")[0], 200)
            status, data = self._send(index, "/api/turn", json.dumps({"history": [request(), {"type": "accept"}]}))
            self.assertEqual(status, 200)
            self.assertEqual(data["verification"]["status"], "passed")
            if expected is not None:
                self.assertEqual((data["deal"], data["profit"]), expected)
            expected = data["deal"], data["profit"]

    def test_http_bad_bodies_and_cross_origin_are_rejected(self):
        for index in range(2):
            for body in ('{', '{}', '{"history":null}', '{"history":[],"seller":{}}',
                         '[' * 1100 + '0' + ']' * 1100):
                with self.subTest(index=index, body=body[:50]):
                    self.assertEqual(self._send(index, "/api/turn", body)[0], 400)
            self.assertEqual(self._send(index, "/api/turn", '{"history":[]}', "https://unrelated.example")[0], 403)


if __name__ == "__main__":
    unittest.main()
