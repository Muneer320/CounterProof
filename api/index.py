"""Vercel adapter; I reuse the same request handling and seller as the local demo."""
import os
from pathlib import Path
import sys
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import Handler


class handler(Handler):
    server_mode = "hosted"

    def parse_request(self):
        if not super().parse_request():
            return False
        # Vercel passes the rewritten path; I restore the shared API route.
        endpoint = parse_qs(urlsplit(self.path).query).get("endpoint", [""])[0]
        if endpoint in ("health", "evidence", "catalog", "run", "turn"):
            self.path = "/api/" + endpoint
        return True

    def _valid_host(self):
        hosts = {"counterproof.muneer320.tech"}
        hosts.update(os.environ.get(key, "") for key in (
            "VERCEL_URL", "VERCEL_BRANCH_URL", "VERCEL_PROJECT_PRODUCTION_URL"))
        hosts.discard("")
        return self.headers.get("Host", "").lower() in hosts

    def _valid_origin(self):
        origin = self.headers.get("Origin")
        return not origin or origin == "https://" + self.headers.get("Host", "")
