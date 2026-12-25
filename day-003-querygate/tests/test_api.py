import json
import unittest
from pathlib import Path

try:
    from fastapi.testclient import TestClient
    from querygate.api import create_app
    HAS_API = True
except ImportError:  # core install without the [api] extra
    HAS_API = False

SCHEMA = json.loads((Path(__file__).parent.parent / "examples" / "schema.json").read_text())


@unittest.skipUnless(HAS_API, "fastapi not installed (optional [api] extra)")
class TestApi(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(create_app())

    def test_health(self):
        self.assertEqual(self.client.get("/health").json(), {"status": "ok"})

    def test_check_blocks_pii(self):
        r = self.client.post("/check", json={
            "sql": "SELECT email FROM customers LIMIT 5", "schema": SCHEMA})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["decision"], "block")

    def test_check_allows_safe(self):
        r = self.client.post("/check", json={
            "sql": "SELECT id FROM orders WHERE tenant_id = 42 LIMIT 5",
            "schema": SCHEMA})
        self.assertEqual(r.json()["decision"], "allow")


if __name__ == "__main__":
    unittest.main()
