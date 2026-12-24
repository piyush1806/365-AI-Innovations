# AgentSpend Guard

**A spending cap for AI agents that checks _before_ the paid call runs — not after.**

Loop budgets (e.g. Microsoft Agent Framework's experimental `AgentBudget`, python-1.29.0, 18 Dec 2026) meter tokens/cost *after* an outer pass finishes, and don't automatically include child agents or paid tools. A single pass can overshoot before the framework notices. AgentSpend Guard closes that gap with **pre-dispatch reservations**: estimate the cost of the next model/tool/sub-agent call, reserve it against one shared pool, and only dispatch if it fits. Commit with actuals afterwards to refund the difference.

## Quickstart (offline, no API keys)

```bash
pip install -e .            # core is stdlib-only
agentspend-guard --max-cost 1.00
# or: PYTHONPATH=src python examples/demo_agent.py
```

Demo: a mock agent plans, searches, delegates to a child researcher ($0.40), then tries a $0.80 paid data API — **blocked pre-dispatch** because only $0.5494 remains. The final write step still runs.

## Use it in your agent

```python
from agentspend_guard import Budget, SpendGuard, BudgetExceeded

guard = SpendGuard(Budget(max_cost="5.00", max_tokens=200_000, max_seconds=600))

try:
    with guard.guard("tool:paid_search", estimated_cost="0.25") as r:
        result = paid_search(query)          # only runs if it fits
        r.actual_cost = result.billed_cost   # refund the difference
except BudgetExceeded as e:
    print(e.reason, "remaining:", e.remaining)  # degrade gracefully
```

Child agents share the same pool: `guard.reserve("child:researcher", "0.40", parent_id=parent.id)`.

## FastAPI service (optional)

```bash
pip install -e ".[api]"
uvicorn agentspend_guard.api:app --port 8000
# POST /reserve  {"label":"tool:x","cost":"0.25"}  -> 201, or 402 if over budget
# POST /commit/{id} {"actual_cost":"0.20"}   POST /release/{id}   GET /budget
```

Or `docker compose up`.

## Tests

```bash
pip install -e ".[api,dev]" && python -m pytest -q   # 11 passed (2026-12-23)
```

## Honest limitations

- Estimates are caller-supplied; a bad estimate gives a bad cap. Example pricing rates are placeholders — supply your provider's rates.
- In-memory, single-process ledger (thread-safe). Multi-replica deployments need a shared store (roadmap: Redis/Postgres backend).
- It cannot undo spend an external service already accepted; it prevents dispatch, which is the point.
- Time budget is checked at reserve time, not mid-call.

MIT licensed. Day 1 of the 365 AI Innovations mission (2026-12-23).
