"""Heuristic pre-execution cost / fan-out estimation from schema statistics.

No database connection and no EXPLAIN: estimates come from declared table
row counts, column distinct-counts, index flags and relationship
cardinality. They are order-of-magnitude gates, not planner numbers —
every assumption is returned so a human can see why a query was flagged.
"""
from __future__ import annotations

import logging
import re

from .models import Estimate, Schema
from .parser import ParsedQuery

log = logging.getLogger("querygate.cost")


def _selectivity(q: ParsedQuery, schema: Schema) -> tuple[float, list[str]]:
    """Fraction of base-table rows surviving WHERE (heuristic)."""
    if not q.has_where:
        return 1.0, ["no WHERE clause: full scan assumed"]
    sel, notes = 1.0, []
    # Equality predicates: col = ?  /  col = 123
    for alias, col in re.findall(r"\b(?:([a-z_][\w]*)\.)?([a-z_][\w]*)\s*=\s*(?:'\?'|\d+)", q.where):
        table = schema.tables.get(q.tables.get(alias, "")) if alias else None
        column = table.columns.get(col) if table else None
        if column and column.distinct:
            s = 1.0 / max(column.distinct, 1)
            notes.append(f"{col} = value selectivity 1/{column.distinct}")
        else:
            s = 0.05
            notes.append(f"{col} = value selectivity assumed 0.05 (no stats)")
        sel *= s
    if re.search(r"\b(between|>=|<=|>|<)\b", q.where) or re.search(r"[<>]=?", q.where):
        sel *= 0.25
        notes.append("range predicate selectivity assumed 0.25")
    if re.search(r"\bin\s*\(", q.where):
        sel *= 0.2
        notes.append("IN-list selectivity assumed 0.2")
    if q.or_in_where:
        sel = min(1.0, sel * 3)
        notes.append("OR in WHERE widens estimate x3")
    return max(sel, 1e-6), notes


def estimate(q: ParsedQuery, schema: Schema) -> Estimate:
    est = Estimate()
    names = [t for t in q.table_names if t in schema.tables]
    if not names:
        est.assumptions.append("no schema statistics for accessed tables; "
                               "cost unknown, structural checks only")
        return est
    base = names[0]
    # Prefer the first FROM table as the driving table when identifiable.
    for alias, table in q.tables.items():
        if table in schema.tables:
            base = table
            break
    sel, notes = _selectivity(q, schema)
    est.assumptions.extend(notes)

    # An equality predicate on an indexed column turns the driving table's
    # full scan into an index probe; joined tables are still read once.
    indexed_eq = False
    for alias, col in re.findall(
            r"\b(?:([a-z_][\w]*)\.)?([a-z_][\w]*)\s*=\s*(?:'\?'|\d+)", q.where):
        table = schema.tables.get(q.tables.get(alias, base)) if alias else schema.tables.get(base)
        if table and table.name == base and col in table.columns \
                and table.columns[col].indexed:
            indexed_eq = True
    scanned = 0.0
    for name in names:
        rows = schema.tables[name].rows
        scanned += rows * sel if (name == base and indexed_eq) else rows
    est.scanned_rows = float(scanned)
    est.assumptions.append(
        "scanned rows = declared rows per accessed table"
        + (f", driving table {base} reduced by indexed equality selectivity"
           if indexed_eq else " (no indexed equality on driving table)"))

    fanout = 1.0
    joined_so_far = {base}
    for join in q.joins:
        if join.kind in ("cross", "comma"):
            other_rows = schema.tables[join.table].rows if join.table in schema.tables else 1000
            fanout *= max(other_rows, 1)
            est.assumptions.append(f"cross/comma join to {join.table}: "
                                   f"fan-out x{other_rows} (cartesian)")
            continue
        rel = None
        for prev in joined_so_far:
            rel = schema.relationship(prev, join.table)
            if rel:
                break
        if rel:
            fanout *= rel.fanout
            est.assumptions.append(
                f"join {rel.left}->{rel.right} {rel.cardinality}: fan-out x{rel.fanout:g}")
        elif join.on_equality:
            fanout *= 5.0
            est.assumptions.append(
                f"join to {join.table} has no cardinality hint: fan-out assumed x5")
        else:
            fanout *= 50.0
            est.assumptions.append(
                f"join to {join.table} without equality condition: fan-out assumed x50")
        joined_so_far.add(join.table)
    est.fanout = fanout
    output = schema.tables[base].rows * sel * fanout
    if q.has_group_by or q.aggregates:
        output = min(output, max(output * 0.1, 1.0)) if q.has_group_by else 1.0
        est.assumptions.append("aggregation/grouping reduces output rows (heuristic)")
    if q.limit is not None:
        output = min(output, q.limit)
    est.output_rows = float(output)
    log.debug("estimate scanned=%s output=%s fanout=%s",
              est.scanned_rows, est.output_rows, est.fanout)
    return est
