import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

try:
    from fastapi.testclient import TestClient
    from safepost.api import app
    from safepost.cli import DEMO
    HAS_API = True
except ImportError:
    HAS_API = False


@unittest.skipUnless(HAS_API, "fastapi not installed (pip install 'safepost[api]')")
class Api(unittest.TestCase):
    def test_health_and_audit(self):
        client = TestClient(app)
        self.assertEqual(client.get("/health").json(), {"status": "ok"})
        resp = client.post("/audit", json=DEMO)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["verdict"], "hold")


if __name__ == "__main__":
    unittest.main()
