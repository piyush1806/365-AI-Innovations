# Architecture — AgentSpend Guard

## Problem / users
Teams running autonomous agents (support, research, FDE deployments) whose loops call paid models, tools and sub-agents. Step limits don't bound money; after-the-fact metering doesn't prevent the expensive call.

## Existing solutions & limits
- Microsoft Agent Framework `AgentBudget` (python-1.29.0, 18 Dec 2026, experimental): token/cost/time stop for `AgentLoopMiddleware`, checked after each outer pass; cost from caller rates; judges/child agents not automatically included. (Sources: PR #10823; release reporting 18-20 Dec 2026.)
- Provider billing alerts: notify after spend, per-account, no per-task/per-child attribution.
- Hand-rolled counters: usually check-then-call without reservation, so parallel/child calls race past the cap.

## Unique value
Reservation semantics (like a card pre-authorisation) for agent spend: reserve → dispatch → commit actuals / release. One pool for parent + children + tools. Framework-agnostic, stdlib core, offline-demoable.

## Data flow
Agent code → `reserve(label, est_cost, est_tokens)` → ledger check (cost/token/time, expiry sweep) → allowed: dispatch call → `commit(actuals)` refunds difference; error → `release`. Rejected: `BudgetExceeded` before dispatch, agent degrades (cheaper model, skip tool, ask human). Every transition appends to an audit ledger + structured log.

## Stack justification
Python 3.10+, stdlib-only core (Decimal money, threading.RLock) for zero-dependency adoption; optional FastAPI extra for a sidecar service other languages/agents can call; pytest; Docker. No LLM dependency — works with any provider, demo needs no keys.

## Security / privacy / scalability / cost
No credentials handled; amounts are Decimal (no float drift); reservation TTL prevents leaked holds; thread-safe for parallel tool calls in one process. Scale-out path: swap in-memory dict for Redis Lua / Postgres row locks keeping the same API. Cost: negligible CPU per call.

## Roadmap
Redis/Postgres backends, per-tool price catalog, OpenTelemetry spans, LangGraph/Agent Framework middleware adapters, budget-aware model routing suggestions, SARIF-style spend report.
