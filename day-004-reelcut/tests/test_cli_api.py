import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from reelcut.cli import main
from reelcut.transcribe import demo_words


class TestCli(unittest.TestCase):
    def test_demo(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = main(["demo"])
        self.assertEqual(rc, 0)
        self.assertIn("fillers_removed", buf.getvalue())

    def test_plan_from_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "words.json"
            p.write_text(json.dumps({"words": [w.to_dict()
                                               for w in demo_words()]}))
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = main(["plan", str(p)])
            self.assertEqual(rc, 0)
            data = json.loads(buf.getvalue())
            self.assertIn("keep_ranges", data)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                self.assertEqual(main(["plan", str(p), "--ass"]), 0)
            self.assertIn("[Events]", buf.getvalue())

    def test_plan_missing_file_errors_cleanly(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(["plan", "/nonexistent/words.json"]), 1)


try:
    import fastapi  # noqa: F401
    from fastapi.testclient import TestClient
    from reelcut.api import create_app
    HAS_API = True
except ImportError:
    HAS_API = False


@unittest.skipUnless(HAS_API, "fastapi not installed (api extra)")
class TestApi(unittest.TestCase):
    def test_health_and_plan(self):
        client = TestClient(create_app())
        self.assertEqual(client.get("/health").json(), {"status": "ok"})
        resp = client.post("/plan", json={
            "words": [w.to_dict() for w in demo_words()],
            "source_duration": 12.0})
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertIn("ass", body)
        self.assertGreater(body["plan"]["summary"]["fillers_removed"], 0)

    def test_plan_validation(self):
        client = TestClient(create_app())
        resp = client.post("/plan", json={
            "words": [{"text": "um", "start": 0, "end": 0.3}]})
        self.assertEqual(resp.status_code, 422)


if __name__ == "__main__":
    unittest.main()
