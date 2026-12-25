import json
import unittest
from pathlib import Path

from querygate import Decision, QueryGate

SCHEMA = json.loads((Path(__file__).parent.parent / "examples" / "schema.json").read_text())


def codes(v):
    return {f.code for f in v.findings}


class TestFanout(unittest.TestCase):
    def setUp(self):
        self.gate = QueryGate(schema=SCHEMA)

    def test_sum_over_one_to_many_warns(self):
        v = self.gate.check(
            "SELECT SUM(o.total_amount) FROM orders o "
            "JOIN order_items i ON i.order_id = o.id")
        self.assertIn("AGGREGATE_FANOUT", codes(v))
        self.assertAlmostEqual(v.estimate.fanout, 3.8)

    def test_count_distinct_is_protected(self):
        v = self.gate.check(
            "SELECT COUNT(DISTINCT o.id) FROM orders o "
            "JOIN order_items i ON i.order_id = o.id")
        self.assertNotIn("AGGREGATE_FANOUT", codes(v))

    def test_many_to_one_join_no_fanout_warning(self):
        v = self.gate.check(
            "SELECT SUM(o.total_amount) FROM orders o "
            "JOIN customers c ON c.id = o.customer_id WHERE o.tenant_id = 42")
        self.assertNotIn("AGGREGATE_FANOUT", codes(v))
        self.assertAlmostEqual(v.estimate.fanout, 1.0)

    def test_cross_join_blocked(self):
        v = self.gate.check("SELECT o.id FROM orders o CROSS JOIN customers c LIMIT 10")
        self.assertIn("CROSS_JOIN", codes(v))
        self.assertTrue(v.blocked)

    def test_comma_join_blocked(self):
        v = self.gate.check("SELECT orders.id FROM orders, customers LIMIT 10")
        self.assertIn("CROSS_JOIN", codes(v))

    def test_join_without_equality_warns(self):
        v = self.gate.check(
            "SELECT o.id FROM orders o JOIN customers c "
            "ON c.country <> 'IN' LIMIT 10")
        self.assertIn("JOIN_WITHOUT_EQUALITY", codes(v))


class TestCost(unittest.TestCase):
    def test_scan_cap_blocks(self):
        gate = QueryGate(schema=SCHEMA,
                         policy={"max_estimated_scan_rows": 1_000_000})
        v = gate.check("SELECT id FROM order_items LIMIT 10")  # 9.1M rows
        self.assertIn("SCAN_TOO_LARGE", codes(v))
        self.assertTrue(v.blocked)

    def test_selectivity_uses_distinct_stats(self):
        gate = QueryGate(schema=SCHEMA)
        v = gate.check("SELECT id FROM orders WHERE tenant_id = 42 LIMIT 10")
        # 2.4M / 850 tenants ~= 2823 rows before LIMIT cap of 10
        self.assertLessEqual(v.estimate.output_rows, 10)
        self.assertTrue(any("tenant_id" in a for a in v.estimate.assumptions))

    def test_no_schema_structural_only(self):
        v = QueryGate().check("SELECT id FROM anything LIMIT 10")
        self.assertEqual(v.decision, Decision.ALLOW)
        self.assertTrue(any("no schema" in a for a in v.estimate.assumptions))


class TestRewriteAndShape(unittest.TestCase):
    def setUp(self):
        self.gate = QueryGate(schema=SCHEMA)

    def test_limit_injected(self):
        v = self.gate.check("SELECT id FROM orders WHERE tenant_id = 42")
        self.assertIn("NO_LIMIT", codes(v))
        self.assertTrue(v.rewritten_sql.endswith("LIMIT 1000"))

    def test_limit_capped(self):
        v = self.gate.check("SELECT id FROM orders WHERE tenant_id = 42 LIMIT 99999")
        self.assertIn("LIMIT_TOO_HIGH", codes(v))
        self.assertIn("LIMIT 1000", v.rewritten_sql)

    def test_limit_kept_when_within_policy(self):
        sql = "SELECT id FROM orders WHERE tenant_id = 42 LIMIT 25"
        self.assertEqual(self.gate.check(sql).rewritten_sql, sql)

    def test_no_rewrite_for_write(self):
        self.assertIsNone(self.gate.check("DELETE FROM orders").rewritten_sql)

    def test_leading_wildcard_like(self):
        v = self.gate.check(
            "SELECT sku FROM order_items WHERE sku LIKE '%ABC' LIMIT 10")
        self.assertIn("LEADING_WILDCARD_LIKE", codes(v))

    def test_function_on_column(self):
        v = self.gate.check(
            "SELECT id FROM orders WHERE lower(status) = 'paid' LIMIT 10")
        self.assertIn("FUNCTION_ON_COLUMN", codes(v))

    def test_not_in_subquery(self):
        v = self.gate.check(
            "SELECT id FROM orders WHERE customer_id NOT IN "
            "(SELECT id FROM customers) LIMIT 10")
        self.assertIn("NOT_IN_SUBQUERY", codes(v))

    def test_unfiltered_large_table(self):
        v = self.gate.check("SELECT id FROM orders LIMIT 10")
        self.assertIn("UNFILTERED_LARGE_TABLE", codes(v))

    def test_verdict_serialisable(self):
        v = self.gate.check("SELECT id FROM orders LIMIT 10")
        d = v.to_dict()
        json.dumps(d)  # must not raise
        self.assertEqual(d["tables"], ["orders"])


if __name__ == "__main__":
    unittest.main()
