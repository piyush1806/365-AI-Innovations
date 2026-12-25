import io
import json
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from querygate import QueryGate, explain, explain_offline
from querygate.cli import main

ROOT = Path(__file__).parent.parent
SCHEMA = json.loads((ROOT / "examples" / "schema.json").read_text())


class TestExplain(unittest.TestCase):
    def test_offline_explanation_mentions_decision_and_fix(self):
        v = QueryGate(schema=SCHEMA).check("SELECT * FROM customers LIMIT 5")
        text = explain_offline(v)
        self.assertIn("block", text)
        self.assertIn("Fix:", text)

    def test_explain_defaults_offline_without_env(self):
        v = QueryGate(schema=SCHEMA).check("SELECT id FROM orders LIMIT 5")
        self.assertEqual(explain(v, "SELECT id FROM orders LIMIT 5"),
                         explain_offline(v))


class TestCli(unittest.TestCase):
    def run_cli(self, argv):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(argv)
        return code, buf.getvalue()

    def test_cli_allow_exit_0(self):
        code, out = self.run_cli(
            ["check", "--sql", "SELECT id FROM orders WHERE tenant_id = 1 LIMIT 5",
             "--schema", str(ROOT / "examples" / "schema.json")])
        self.assertEqual(code, 0)
        self.assertIn("Decision:", out)

    def test_cli_block_exit_2_json(self):
        code, out = self.run_cli(
            ["check", "--sql", "DROP TABLE orders", "--json",
             "--schema", str(ROOT / "examples" / "schema.json")])
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["decision"], "block")


if __name__ == "__main__":
    unittest.main()
