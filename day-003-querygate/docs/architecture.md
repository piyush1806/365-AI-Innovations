# QueryGate architecture

## Problem and users

Data agents and text-to-SQL features execute model-written SQL that no human
reviewed. Failure modes: writes/DDL smuggled into a "read" query, cross-tenant
leaks from a missing predicate, PII/secret columns in the answer, cartesian
joins and full scans (denial of wallet), and silently wrong aggregates from
join fan-out. Users: teams shipping analytics copilots / data agents who need
a deterministic gate between the model and the database.

Existing limits: prompt instructions are unenforceable; DB roles/RLS/timeouts
bound blast radius but don't explain *why* to the agent or catch wrong-number
queries; `EXPLAIN` gates need a live connection per dialect; LLM judges are
slow, costly and non-deterministic for a safety decision.

## Design

```
agent SQL ─► parser ─► policy checks ─► cost/fan-out estimate ─► verdict
             (normalise,   (structural,     (declared stats,        allow /
              extract)      schema, PII,     selectivity,            warn /
                            tenant, joins)   cardinality)            block
                                                    │
                              safe LIMIT rewrite ◄──┘   + explanation
                              (offline template; optional LLM polish)
```

- `parser.py` — strips comments and string literals first, so payloads hidden
  in them neither trigger nor evade checks; extracts tables/aliases, joins,
  aggregates, predicates, LIMIT. Deliberately not a full grammar (see limits).
- `models.py` — `Schema` (tables, rows, column tags/distinct/indexed,
  relationship cardinality), `Policy`, `Finding`, `Estimate`, `Verdict`.
- `cost.py` — heuristic scan/output estimation. Equality selectivity from
  distinct-counts (else 0.05), range 0.25, IN 0.2, OR widens ×3; indexed
  equality on the driving table turns its scan into a probe; join fan-out
  from declared cardinality (many-to-one ×1, one-to-many ×avg_children,
  many-to-many ×25, unknown equality join ×5, cross join ×table rows).
  Every assumption is returned in the verdict.
- `guard.py` — the check pipeline and scoring (100 − 40/block − 10/warn).
  Multiplicity check: `SUM`/`AVG`/`COUNT` without `DISTINCT` over a join
  with estimated fan-out > 1.
- `explain.py` — deterministic offline explanation; optional
  OpenAI-compatible LLM rewrite (`QUERYGATE_LLM=1`, key from env only).
  The decision never depends on the LLM.
- `cli.py` / `api.py` — CLI (exit 0/2 for CI and agent loops) and optional
  FastAPI sidecar. Core has **zero dependencies** (stdlib, Python ≥ 3.10).

## Security / privacy / scalability / cost

- No credentials in code; the only secret read is `OPENAI_API_KEY` from the
  environment for optional explanation polish, never logged.
- No database connection, no network in the core path: a check is pure CPU
  over a short string, so it scales horizontally and adds ~ms latency and
  zero per-query model cost.
- Findings are structured (`code`, `severity`, `message`, `suggestion`) so an
  agent can self-repair and retry, and a SIEM/audit log can ingest them.
- Defence in depth: keep the read-only role, statement timeout, RLS and
  curated views in the database. QueryGate explains and pre-filters; the
  database enforces.

## Agentic workflow fit

`check → if blocked, return findings to the agent as tool error → agent
rewrites → re-check (bounded retries) → run rewritten_sql`. Composes with
Day 1 AgentSpend Guard (budget the retry loop) and Day 2 CiteGate (verify
the final answer's claims against returned rows).
