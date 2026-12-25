"""QueryGate: pre-execution policy gate for agent-generated SQL.

Pipeline: parse -> structural checks -> schema/policy checks -> cost &
multiplicity checks -> safe LIMIT rewrite -> verdict. Deterministic and
offline; an LLM is never required to decide whether a query may run.
"""
from __future__ import annotations

import logging
import re

from .cost import estimate
from .models import (Decision, Finding, Policy, Schema, Severity, Verdict)
from .parser import ParsedQuery, parse

log = logging.getLogger("querygate")

# Aggregates whose value is silently inflated by join fan-out.
FANOUT_SENSITIVE = {"sum", "avg", "count"}


class QueryGate:
    def __init__(self, schema: Schema | dict | None = None,
                 policy: Policy | dict | None = None):
        self.schema = schema if isinstance(schema, Schema) else Schema.from_dict(schema)
        self.policy = policy if isinstance(policy, Policy) else Policy.from_dict(policy)

    # -- helpers ---------------------------------------------------------
    def _selected_columns(self, q: ParsedQuery) -> list[tuple[str, str]]:
        """(table, column) pairs the query exposes, expanding SELECT *."""
        out: list[tuple[str, str]] = []
        for alias, col in q.qualified_columns:
            table = q.tables.get(alias)
            if table:
                if col == "*":
                    out += [(table, c) for c in
                            self.schema.tables.get(table, _empty()).columns]
                else:
                    out.append((table, col))
        if q.select_star and not any(c == "*" for _, c in q.qualified_columns):
            for table in q.table_names:
                out += [(table, c) for c in
                        self.schema.tables.get(table, _empty()).columns]
        # Bare column names in the select list.
        for item in q.selected:
            m = re.match(r"^([a-z_][\w]*)$", item)
            if m:
                for table in q.table_names:
                    if m.group(1) in self.schema.tables.get(table, _empty()).columns:
                        out.append((table, m.group(1)))
        return sorted(set(out))

    def _rewrite_limit(self, q: ParsedQuery) -> str | None:
        if q.kind not in ("select", "with") or q.statement_count > 1:
            return None
        sql = q.original.rstrip().rstrip(";").strip()
        cap = self.policy.max_rows_returned
        if q.limit is None:
            return f"{sql} LIMIT {cap}"
        if q.limit > cap:
            return re.sub(r"(?i)\blimit\s+\d+", f"LIMIT {cap}", sql, count=1)
        return sql

    # -- main ------------------------------------------------------------
    def check(self, sql: str) -> Verdict:
        p, schema = self.policy, self.schema
        q = parse(sql)
        findings: list[Finding] = []
        add = lambda code, sev, msg, sug="": findings.append(Finding(code, sev, msg, sug))  # noqa: E731

        # Structural safety ------------------------------------------------
        if q.statement_count > 1:
            add("MULTI_STATEMENT", Severity.BLOCK,
                f"{q.statement_count} statements in one submission; agents may run one read query",
                "Submit a single SELECT.")
        if q.kind not in ("select", "with"):
            add("NOT_SELECT", Severity.BLOCK,
                f"statement starts with '{q.kind or '?'}', not SELECT",
                "Data agents get read-only access; use a SELECT.")
        # Write keywords inside a SELECT (e.g. SELECT ... INTO, CTE writes).
        writes = [w for w in q.write_keywords if w != q.kind]
        if writes and q.kind in ("select", "with"):
            add("WRITE_KEYWORD", Severity.BLOCK,
                f"write/DDL keyword(s) present: {', '.join(writes)}",
                "Remove the write; QueryGate only approves reads.")
        denied_fn = [f for f in q.functions if f in p.denied_functions]
        if denied_fn:
            add("DENIED_FUNCTION", Severity.BLOCK,
                f"denied function(s): {', '.join(denied_fn)}",
                "These enable delay, file or command access; remove them.")

        # Schema / allowlist ----------------------------------------------
        known = set(schema.tables)
        unknown = [t for t in q.table_names if known and t not in known
                   and t not in q.cte_names]
        if unknown:
            sev = Severity.BLOCK if p.unknown_table == "block" else Severity.WARN
            add("UNKNOWN_TABLE", sev,
                f"table(s) not in the approved schema: {', '.join(unknown)}",
                "Query only curated views/tables in the schema allowlist.")
        for alias, col in q.qualified_columns:
            table = q.tables.get(alias)
            if table in known and col != "*" and \
                    col not in schema.tables[table].columns:
                add("UNKNOWN_COLUMN", Severity.WARN,
                    f"{table}.{col} is not in the declared schema",
                    "Check for a hallucinated column name.")
                break

        # Sensitive columns -------------------------------------------------
        for table, col in self._selected_columns(q):
            column = schema.tables.get(table, _empty()).columns.get(col)
            tags = column.tags if column else []
            denied_name = any(d.lower() in col for d in p.denied_columns)
            if "secret" in tags or denied_name:
                add("SECRET_COLUMN", Severity.BLOCK,
                    f"{table}.{col} is tagged secret / denied by policy",
                    "Remove it; secrets must never reach an agent answer.")
            elif "pii" in tags and p.block_pii:
                add("PII_COLUMN", Severity.BLOCK,
                    f"{table}.{col} is tagged PII and policy blocks PII exposure",
                    "Use a masked view or aggregate instead of row-level PII.")
            elif "pii" in tags:
                add("PII_COLUMN", Severity.WARN,
                    f"{table}.{col} is tagged PII", "Confirm this exposure is intended.")
        if q.select_star and not p.allow_select_star:
            add("SELECT_STAR", Severity.WARN,
                "SELECT * exposes every column, including ones added later",
                "List the columns the answer actually needs.")

        # Tenant isolation ---------------------------------------------------
        if p.require_tenant_predicate:
            needs = [t for t in q.table_names
                     if p.tenant_column in schema.tables.get(t, _empty()).columns]
            has_pred = bool(re.search(
                rf"\b(?:[a-z_][\w]*\.)?{re.escape(p.tenant_column)}\s*=", q.where))
            if needs and not has_pred:
                add("MISSING_TENANT_PREDICATE", Severity.BLOCK,
                    f"table(s) {', '.join(needs)} are tenant-scoped but WHERE has no "
                    f"{p.tenant_column} = ... predicate",
                    "Add the tenant predicate (and keep DB row-level security on).")

        # Join shape ----------------------------------------------------------
        for join in q.joins:
            if join.kind in ("cross", "comma"):
                add("CROSS_JOIN", Severity.BLOCK,
                    f"cartesian join to {join.table}",
                    "Join on a key, or pre-aggregate each side.")
            elif not join.on_equality:
                add("JOIN_WITHOUT_EQUALITY", Severity.WARN,
                    f"join to {join.table} has no equality condition",
                    "Add an ON key equality; range/inequality joins explode rows.")

        # Cost ----------------------------------------------------------------
        est = estimate(q, schema)
        if est.scanned_rows > p.max_estimated_scan_rows:
            add("SCAN_TOO_LARGE", Severity.BLOCK,
                f"estimated scan {est.scanned_rows:,.0f} rows exceeds policy "
                f"{p.max_estimated_scan_rows:,}",
                "Add selective filters or query a pre-aggregated view.")
        elif est.scanned_rows > p.max_estimated_scan_rows * 0.25:
            add("SCAN_LARGE", Severity.WARN,
                f"estimated scan {est.scanned_rows:,.0f} rows is a large fraction "
                "of the policy cap", "Consider a date/tenant filter.")
        if est.output_rows > p.max_estimated_output_rows:
            add("OUTPUT_TOO_LARGE", Severity.BLOCK,
                f"estimated output {est.output_rows:,.0f} rows exceeds policy "
                f"{p.max_estimated_output_rows:,}",
                "Aggregate or filter before returning rows to the agent.")

        # Multiplicity: fan-out silently inflating aggregates ----------------
        sensitive = [(fn, d) for fn, d in q.aggregates if fn in FANOUT_SENSITIVE]
        if sensitive and q.joins and est.fanout > 1.0:
            unprotected = [fn for fn, has_distinct in sensitive if not has_distinct]
            if unprotected:
                add("AGGREGATE_FANOUT", Severity.WARN,
                    f"{'/'.join(sorted(set(unprotected))).upper()} over a join with "
                    f"estimated fan-out x{est.fanout:g}: duplicate rows can inflate "
                    "the result (multiplicity blind spot)",
                    "Use COUNT(DISTINCT key), pre-aggregate the many-side in a CTE, "
                    "or verify the join is many-to-one and declare it in the schema.")
        if q.aggregates and not q.has_group_by and len(q.selected) > len(q.aggregates):
            add("MIXED_AGGREGATE", Severity.WARN,
                "aggregate mixed with bare columns and no GROUP BY",
                "Add GROUP BY or remove the bare columns.")

        # Query-shape warnings --------------------------------------------------
        big_tables = [t for t in q.table_names
                      if schema.tables.get(t, _empty()).rows >= 100_000]
        if big_tables and not q.has_where and not q.aggregates:
            add("UNFILTERED_LARGE_TABLE", Severity.WARN,
                f"no WHERE on large table(s): {', '.join(big_tables)}",
                "Add a selective filter.")
        if q.limit is None and not q.aggregates:
            add("NO_LIMIT", Severity.WARN,
                f"no LIMIT; rewrite caps results at {p.max_rows_returned}",
                "Add an explicit LIMIT.")
        elif q.limit is not None and q.limit > p.max_rows_returned:
            add("LIMIT_TOO_HIGH", Severity.WARN,
                f"LIMIT {q.limit} exceeds policy {p.max_rows_returned}; rewrite caps it",
                f"Use LIMIT {p.max_rows_returned} or paginate.")
        if q.leading_wildcard_like:
            add("LEADING_WILDCARD_LIKE", Severity.WARN,
                "LIKE with a leading % cannot use a normal index",
                "Use a prefix match or a search index.")
        if q.function_on_column_in_where:
            add("FUNCTION_ON_COLUMN", Severity.WARN,
                "function applied to a column in WHERE defeats indexes",
                "Compare the raw column to a computed bound instead.")
        if q.not_in_subquery:
            add("NOT_IN_SUBQUERY", Severity.WARN,
                "NOT IN (SELECT ...) returns nothing if the subquery yields a NULL",
                "Use NOT EXISTS.")
        if q.has_union:
            add("UNION_PRESENT", Severity.INFO,
                "UNION present; each branch was checked as one statement",
                "Prefer UNION ALL if duplicates are acceptable.")

        # Verdict ---------------------------------------------------------------
        if any(f.severity is Severity.BLOCK for f in findings):
            decision = Decision.BLOCK
        elif any(f.severity is Severity.WARN for f in findings):
            decision = Decision.ALLOW_WITH_WARNINGS
        else:
            decision = Decision.ALLOW
        score = max(0, 100 - 40 * sum(f.severity is Severity.BLOCK for f in findings)
                    - 10 * sum(f.severity is Severity.WARN for f in findings)
                    - 2 * sum(f.severity is Severity.INFO for f in findings))
        verdict = Verdict(decision=decision, score=score, findings=findings,
                          estimate=est, rewritten_sql=self._rewrite_limit(q),
                          tables=q.table_names)
        log.info("decision=%s score=%s tables=%s findings=%s",
                 decision.value, score, q.table_names,
                 [f.code for f in findings])
        return verdict


class _Empty:
    rows = 0
    columns: dict = {}


def _empty() -> _Empty:
    return _Empty()
