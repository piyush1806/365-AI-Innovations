"""Lightweight, dependency-free SQL analysis.

This is deliberately *not* a full SQL grammar. It normalises the statement
(comments and string literals removed, so payloads hidden in them cannot
fool or trigger the checks), then extracts the facts the policy layer needs:
statement kind, tables/aliases, joins, aggregates, predicates, LIMIT.

Limit: exotic dialect syntax may be misread. QueryGate is a pre-flight
gate in front of — never instead of — a read-only DB role, statement
timeout and row-level security in the database itself.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

KEYWORDS = {
    "where", "group", "order", "limit", "having", "join", "inner", "left",
    "right", "full", "cross", "outer", "on", "union", "intersect", "except",
    "as", "and", "or", "not", "in", "is", "null", "between", "like", "case",
    "when", "then", "else", "end", "distinct", "all", "asc", "desc",
    "offset", "fetch", "window", "over", "partition", "by", "select",
    "from", "with", "recursive", "exists", "any", "some", "cast",
}
WRITE_KEYWORDS = {
    "insert", "update", "delete", "drop", "alter", "truncate", "create",
    "grant", "revoke", "merge", "replace", "vacuum", "analyze", "call",
    "execute", "exec", "set", "show", "use", "into",
}
AGGREGATES = ("sum", "count", "avg", "min", "max", "string_agg", "array_agg")


@dataclass
class Join:
    table: str
    alias: str
    kind: str               # inner | left | right | full | cross | comma
    on_equality: bool = False


@dataclass
class ParsedQuery:
    original: str
    normalized: str
    statement_count: int = 1
    kind: str = ""                       # select | with | other first keyword
    tables: dict[str, str] = field(default_factory=dict)   # alias -> table
    cte_names: set[str] = field(default_factory=set)
    joins: list[Join] = field(default_factory=list)
    select_star: bool = False
    selected: list[str] = field(default_factory=list)      # raw select items
    qualified_columns: list[tuple[str, str]] = field(default_factory=list)
    where: str = ""
    has_where: bool = False
    has_group_by: bool = False
    distinct: bool = False
    aggregates: list[tuple[str, bool]] = field(default_factory=list)  # (fn, has_distinct)
    limit: int | None = None
    functions: list[str] = field(default_factory=list)
    write_keywords: list[str] = field(default_factory=list)
    has_union: bool = False
    subqueries: int = 0
    leading_wildcard_like: bool = False
    function_on_column_in_where: bool = False
    or_in_where: bool = False
    not_in_subquery: bool = False

    @property
    def table_names(self) -> list[str]:
        return sorted(set(self.tables.values()))


def _normalize(sql: str) -> tuple[str, bool]:
    """Strip comments, replace string literals with '?'. Returns (sql, leading-% LIKE seen)."""
    leading_like = bool(re.search(r"like\s+'%", sql, re.I))
    sql = re.sub(r"/\*.*?\*/", " ", sql, flags=re.S)
    sql = re.sub(r"--[^\n]*", " ", sql)
    sql = re.sub(r"'(?:[^']|'')*'", "'?'", sql)
    sql = re.sub(r'"(?:[^"]|"")*"', lambda m: m.group(0).strip('"'), sql)
    sql = re.sub(r"`([^`]*)`", r"\1", sql)
    return sql.strip().rstrip(";").strip(), leading_like


def parse(sql: str) -> ParsedQuery:
    if not sql or not sql.strip():
        raise ValueError("empty SQL")
    normalized, leading_like = _normalize(sql)
    low = normalized.lower()
    q = ParsedQuery(original=sql.strip(), normalized=normalized,
                    leading_wildcard_like=leading_like)
    q.statement_count = len([s for s in normalized.split(";") if s.strip()])
    first = re.match(r"\(?\s*([a-z_]+)", low)
    q.kind = first.group(1) if first else ""
    q.has_union = bool(re.search(r"\bunion\b", low))
    q.subqueries = len(re.findall(r"\(\s*select\b", low))
    q.distinct = bool(re.search(r"\bselect\s+distinct\b", low))
    q.has_group_by = bool(re.search(r"\bgroup\s+by\b", low))
    q.functions = sorted(set(re.findall(r"\b([a-z_][a-z0-9_]*)\s*\(", low)) - KEYWORDS)
    q.write_keywords = sorted({w for w in WRITE_KEYWORDS
                               if re.search(rf"\b{w}\b", low)})
    # `into` only matters as SELECT ... INTO; plain keyword scan covers it.
    for fn in AGGREGATES:
        for m in re.finditer(rf"\b{fn}\s*\(\s*(distinct\s+)?", low):
            q.aggregates.append((fn, bool(m.group(1))))

    m = re.search(r"\blimit\s+(\d+)", low)
    q.limit = int(m.group(1)) if m else None

    # CTE names:  WITH name AS (...), name2 AS (...)
    if q.kind == "with":
        q.cte_names = set(re.findall(r"(?:with|,)\s+([a-z_][\w]*)\s+as\s*\(", low))

    # Tables + aliases after FROM / JOIN (skip subquery parens and CTEs).
    for m in re.finditer(
            r"\b(from|join)\s+([a-z_][\w]*(?:\.[a-z_][\w]*)?)"
            r"(?:\s+(?:as\s+)?([a-z_][\w]*))?", low):
        table = m.group(2).split(".")[-1]
        alias = m.group(3) if m.group(3) and m.group(3) not in KEYWORDS else table
        if table in q.cte_names:
            q.tables[alias] = table
            continue
        q.tables[alias] = table
        if m.group(1) == "join":
            before = low[max(0, m.start() - 12):m.start()]
            kind = ("cross" if "cross" in before else
                    "left" if "left" in before else
                    "right" if "right" in before else
                    "full" if "full" in before else "inner")
            tail = low[m.end():m.end() + 200]
            on_eq = bool(re.match(r"\s*on\b[^)]*?[\w.]+\s*=\s*[\w.]+", tail))
            q.joins.append(Join(table=table, alias=alias, kind=kind, on_equality=on_eq))
    # Comma join in FROM list:  FROM a, b
    from_seg = re.search(r"\bfrom\b(.*?)(?:\bwhere\b|\bgroup\b|\border\b|\blimit\b|$)",
                         low, re.S)
    if from_seg and "," in from_seg.group(1) and "(" not in from_seg.group(1):
        for part in from_seg.group(1).split(",")[1:]:
            tm = re.match(r"\s*([a-z_][\w]*)", part)
            if tm and tm.group(1) not in KEYWORDS:
                q.tables.setdefault(tm.group(1), tm.group(1))
                q.joins.append(Join(table=tm.group(1), alias=tm.group(1), kind="comma"))

    # Select list (first SELECT ... FROM)
    sel = re.search(r"\bselect\b(.*?)\bfrom\b", low, re.S)
    if sel:
        items = [i.strip() for i in sel.group(1).split(",") if i.strip()]
        q.selected = items
        q.select_star = any(i == "*" or i.endswith(".*") for i in items)
    q.qualified_columns = [(a, c) for a, c in
                           re.findall(r"\b([a-z_][\w]*)\.([a-z_][\w]*|\*)", low)
                           if a not in KEYWORDS]

    where = re.search(r"\bwhere\b(.*?)(?:\bgroup\s+by\b|\bhaving\b|\border\s+by\b|"
                      r"\blimit\b|\bunion\b|$)", low, re.S)
    if where:
        q.has_where = True
        q.where = where.group(1).strip()
        q.or_in_where = bool(re.search(r"\bor\b", q.where))
        q.not_in_subquery = bool(re.search(r"\bnot\s+in\s*\(\s*select\b", q.where))
        q.function_on_column_in_where = bool(
            re.search(r"\b(lower|upper|trim|date|cast|abs|length|substr|substring|"
                      r"year|month|day)\s*\(\s*[a-z_][\w.]*\s*\)\s*(=|<|>|like|in)",
                      q.where))
    return q
