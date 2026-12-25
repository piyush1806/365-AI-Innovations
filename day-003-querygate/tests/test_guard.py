import json
import unittest
from pathlib import Path

from querygate import Decision, QueryGate

SCHEMA = json.loads((Path(__file__).parent.parent / "examples" / "schema.json").read_text())


def codes(verdict):
    return {f.code for f in verdict.findings}


class TestStructural(unittest.TestCase):
    def setUp(self):
        self.gate = QueryGate(schema=SCHEMA)

    def test_safe_query_allowed(self):
        gate = QueryGate(schema=SCHEMA,
                         policy={"max_estimated_scan_rows": 50_000_000})
        v = gate.check(
            "SELECT status, COUNT(*) AS n FROM orders WHERE status = 'paid' "
            "GROUP BY status LIMIT 50")
        self.assertEqual(v.decision, Decision.ALLOW)
        self.assertEqual(v.score, 100)

    def test_delete_blocked(self):
        v = self.gate.check("DELETE FROM orders WHERE id = 1")
        self.assertTrue(v.blocked)
        self.assertIn("NOT_SELECT", codes(v))

    def test_multi_statement_blocked(self):
        v = self.gate.check("SELECT id FROM orders LIMIT 1; DROP TABLE orders")
        self.assertTrue(v.blocked)
        self.assertIn("MULTI_STATEMENT", codes(v))

    def test_select_into_blocked(self):
        v = self.gate.check("SELECT id INTO backup FROM orders LIMIT 10")
        self.assertIn("WRITE_KEYWORD", codes(v))
        self.assertTrue(v.blocked)

    def test_denied_function_blocked(self):
        v = self.gate.check("SELECT pg_sleep(10) FROM orders LIMIT 1")
        self.assertIn("DENIED_FUNCTION", codes(v))
        self.assertTrue(v.blocked)

    def test_keyword_inside_string_literal_ignored(self):
        v = self.gate.check(
            "SELECT id FROM orders WHERE status = 'delete drop update' LIMIT 5")
        self.assertNotIn("WRITE_KEYWORD", codes(v))
        self.assertFalse(v.blocked)

    def test_comment_payload_ignored(self):
        v = self.gate.check("SELECT id FROM orders LIMIT 5 -- ; DROP TABLE orders")
        self.assertFalse(v.blocked)

    def test_cte_select_allowed(self):
        v = self.gate.check(
            "WITH recent AS (SELECT id, status FROM orders WHERE status = 'paid') "
            "SELECT status, COUNT(*) AS n FROM recent GROUP BY status LIMIT 10")
        self.assertNotIn("UNKNOWN_TABLE", codes(v))
        self.assertFalse(v.blocked)

    def test_empty_sql_raises(self):
        with self.assertRaises(ValueError):
            self.gate.check("   ")


class TestPolicy(unittest.TestCase):
    def setUp(self):
        self.gate = QueryGate(schema=SCHEMA)

    def test_unknown_table_blocked(self):
        v = self.gate.check("SELECT id FROM payroll LIMIT 10")
        self.assertIn("UNKNOWN_TABLE", codes(v))
        self.assertTrue(v.blocked)

    def test_unknown_table_warn_mode(self):
        gate = QueryGate(schema=SCHEMA, policy={"unknown_table": "warn"})
        v = gate.check("SELECT id FROM payroll LIMIT 10")
        self.assertEqual(v.decision, Decision.ALLOW_WITH_WARNINGS)

    def test_secret_column_blocked(self):
        v = self.gate.check("SELECT c.password_hash FROM customers c LIMIT 5")
        self.assertIn("SECRET_COLUMN", codes(v))
        self.assertTrue(v.blocked)

    def test_pii_column_blocked_by_default(self):
        v = self.gate.check("SELECT email FROM customers LIMIT 5")
        self.assertIn("PII_COLUMN", codes(v))
        self.assertTrue(v.blocked)

    def test_pii_warn_when_policy_allows(self):
        gate = QueryGate(schema=SCHEMA, policy={"block_pii": False})
        v = gate.check("SELECT email FROM customers LIMIT 5")
        self.assertEqual(v.decision, Decision.ALLOW_WITH_WARNINGS)

    def test_select_star_expands_to_pii(self):
        v = self.gate.check("SELECT * FROM customers LIMIT 5")
        self.assertIn("SELECT_STAR", codes(v))
        self.assertTrue(v.blocked)  # star exposes pii/secret columns

    def test_denied_column_substring(self):
        gate = QueryGate(schema=SCHEMA, policy={"denied_columns": ["total_amount"]})
        v = gate.check("SELECT total_amount FROM orders LIMIT 5")
        self.assertTrue(v.blocked)

    def test_unknown_column_warns(self):
        v = self.gate.check("SELECT o.discount_code FROM orders o LIMIT 5")
        self.assertIn("UNKNOWN_COLUMN", codes(v))


class TestTenant(unittest.TestCase):
    def setUp(self):
        self.gate = QueryGate(schema=SCHEMA,
                              policy={"require_tenant_predicate": True})

    def test_missing_tenant_predicate_blocked(self):
        v = self.gate.check("SELECT id FROM orders LIMIT 10")
        self.assertIn("MISSING_TENANT_PREDICATE", codes(v))
        self.assertTrue(v.blocked)

    def test_tenant_predicate_passes(self):
        v = self.gate.check("SELECT id FROM orders WHERE tenant_id = 42 LIMIT 10")
        self.assertNotIn("MISSING_TENANT_PREDICATE", codes(v))

    def test_qualified_tenant_predicate_passes(self):
        v = self.gate.check(
            "SELECT o.id FROM orders o JOIN customers c ON c.id = o.customer_id "
            "WHERE o.tenant_id = 42 LIMIT 10")
        self.assertNotIn("MISSING_TENANT_PREDICATE", codes(v))


if __name__ == "__main__":
    unittest.main()
