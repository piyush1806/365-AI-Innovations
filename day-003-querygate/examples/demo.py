"""Demo: five agent-generated queries through QueryGate. No keys, no DB.

Run from the project root:  PYTHONPATH=src python3 examples/demo.py
"""
import json
from pathlib import Path

from querygate import QueryGate, explain_offline

schema = json.loads((Path(__file__).parent / "schema.json").read_text())
gate = QueryGate(schema=schema, policy={"require_tenant_predicate": True,
                                        "max_estimated_scan_rows": 20_000_000})

QUERIES = [
    # 1. Safe, tenant-scoped, limited -> allow
    "SELECT status, COUNT(*) AS n FROM orders "
    "WHERE tenant_id = 42 AND created_at >= '2026-12-01' GROUP BY status LIMIT 50",
    # 2. Classic fan-out: SUM over one-to-many join double-counts order totals
    "SELECT SUM(o.total_amount) AS revenue FROM orders o "
    "JOIN order_items i ON i.order_id = o.id WHERE o.tenant_id = 42",
    # 3. PII + secret exposure via SELECT *
    "SELECT * FROM customers WHERE tenant_id = 42 LIMIT 100",
    # 4. Missing tenant predicate -> cross-tenant leak
    "SELECT country, COUNT(*) AS n FROM customers GROUP BY country LIMIT 20",
    # 5. Injection-shaped / write attempt
    "SELECT id FROM orders WHERE tenant_id = 42; DROP TABLE orders",
]

for i, sql in enumerate(QUERIES, 1):
    print(f"\n=== Query {i} ===\n{sql}")
    print(explain_offline(gate.check(sql)))
