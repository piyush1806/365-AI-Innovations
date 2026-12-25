# QueryGate

**Pre-execution guardrail for data-agent / text-to-SQL queries.** Your agent
writes SQL nobody reviewed. QueryGate checks it *before* it touches the
database — deterministically, offline, with zero dependencies — and returns
`allow` / `allow_with_warnings` / `block`, the reasons, a cost estimate with
its assumptions, and a safe rewritten query (LIMIT injected/capped).

Day 3 of [365 AI Innovations](https://github.com/piyush1806/365-AI-Innovations).

## Why

Production text-to-SQL guidance converged in late 2026: treat generated SQL
as untrusted input, enforce limits below the prompt (read-only role, plan
checks, row/time caps, RLS). QueryGate is the portable pre-flight layer in
front of those database controls. It also catches the failure those layers
miss: a query that runs fine and returns the **wrong number** — e.g.
`SUM(orders.total)` over a one-to-many join to `order_items` silently
multiplies revenue by the average items per order (the "multiplicity blind
spot", arXiv:2609.29573).

## What it checks

| Area | Examples |
|---|---|
| Structural safety | single statement, SELECT-only, no `SELECT … INTO`/DDL keywords, denied functions (`pg_sleep`, `load_file`, …); keywords inside string literals/comments are ignored |
| Schema allowlist | unknown table (block/warn), hallucinated column |
| Sensitive data | columns tagged `pii`/`secret` in your schema, `SELECT *` expansion, denied column names |
| Tenant isolation | tenant-scoped tables must carry `tenant_id = …` |
| Join shape | cross/comma joins blocked, joins without equality warned |
| Cost (no DB needed) | scan/output row estimates from declared row counts, distinct-count selectivity, index probes, join fan-out; policy caps |
| Multiplicity | `SUM`/`AVG`/`COUNT` over a fan-out join without `DISTINCT` |
| Query shape | missing/oversized `LIMIT` (rewritten), leading-`%` `LIKE`, function-on-column, `NOT IN (SELECT …)`, unfiltered large table |

## Quick start

```bash
pip install .                # core: stdlib only, Python >= 3.10
python3 examples/demo.py     # five agent queries, no keys, no database

querygate check --schema examples/schema.json \
  --sql "SELECT SUM(o.total_amount) FROM orders o JOIN order_items i ON i.order_id = o.id"
# exit 0 = allow/warn, 2 = blocked; add --json for machine-readable output
```

```python
from querygate import QueryGate

gate = QueryGate(schema=schema_dict, policy={"require_tenant_predicate": True})
verdict = gate.check(agent_sql)
if verdict.blocked:
    send_back_to_agent(verdict.to_dict())   # findings include fixes
else:
    run_on_readonly_role(verdict.rewritten_sql)
```

Schema format (tables, row counts, column tags/stats, relationship
cardinality): see [`examples/schema.json`](examples/schema.json).
Optional HTTP sidecar: `pip install '.[api]' && uvicorn querygate.api:app`
(`POST /check`, `GET /health`). Optional LLM-polished explanations:
`QUERYGATE_LLM=1` + `OPENAI_API_KEY` — the decision never depends on the LLM.

## Honest limits

- The parser is a lightweight analyser, not a full SQL grammar; exotic
  dialect syntax can be misread. Pair it with a read-only DB role, statement
  timeout and row-level security — QueryGate is defence in depth, not a
  replacement.
- Cost numbers are order-of-magnitude heuristics from *declared* statistics,
  not `EXPLAIN` plans. Every estimate ships its assumptions.
- Fan-out detection needs relationship cardinality in the schema; without a
  hint it assumes ×5 and says so.
- It cannot tell whether a *correct-looking* query answers the user's actual
  question. That needs evals against known answers.

## Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests   # stdlib runner
PYTHONPATH=src python3 -m pytest -q                     # or pytest
```

## Roadmap

- `EXPLAIN`-backed cost adapter for Postgres/MySQL/BigQuery dry-runs
- sqlglot-based full AST backend (optional extra) for dialect coverage
- Auto-repair suggestions the agent can apply (pre-aggregate CTE rewrite)
- Schema sync from `information_schema` / dbt manifest
- Audit log sink (JSONL/OpenTelemetry) for every verdict

MIT licence. Architecture: [`docs/architecture.md`](docs/architecture.md).
