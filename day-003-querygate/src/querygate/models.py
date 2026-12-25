"""Core data models for QueryGate (stdlib only, no credentials, no network)."""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Any


class Severity(str, Enum):
    BLOCK = "block"
    WARN = "warn"
    INFO = "info"


class Decision(str, Enum):
    ALLOW = "allow"
    ALLOW_WITH_WARNINGS = "allow_with_warnings"
    BLOCK = "block"


@dataclass
class Column:
    name: str
    type: str = "text"
    tags: list[str] = field(default_factory=list)  # e.g. ["pii"], ["secret"]
    distinct: int | None = None  # approx distinct values, for selectivity
    indexed: bool = False

    @classmethod
    def from_dict(cls, name: str, data: dict[str, Any] | None) -> "Column":
        data = data or {}
        return cls(name=name.lower(), type=str(data.get("type", "text")),
                   tags=[str(t).lower() for t in data.get("tags", [])],
                   distinct=data.get("distinct"), indexed=bool(data.get("indexed", False)))


@dataclass
class Table:
    name: str
    rows: int = 0
    columns: dict[str, Column] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, name: str, data: dict[str, Any]) -> "Table":
        cols = {c.lower(): Column.from_dict(c, v if isinstance(v, dict) else {})
                for c, v in (data.get("columns") or {}).items()}
        return cls(name=name.lower(), rows=int(data.get("rows", 0)), columns=cols)


@dataclass
class Relationship:
    """Cardinality hint: joining `left` to `right` multiplies left rows by ~fanout."""
    left: str
    right: str
    cardinality: str = "many_to_one"  # many_to_one | one_to_many | many_to_many
    avg_children: float | None = None

    @property
    def fanout(self) -> float:
        if self.cardinality == "many_to_one":
            return 1.0
        if self.cardinality == "one_to_many":
            return float(self.avg_children or 10.0)
        return float(self.avg_children or 25.0)  # many_to_many


@dataclass
class Schema:
    tables: dict[str, Table] = field(default_factory=dict)
    relationships: list[Relationship] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "Schema":
        data = data or {}
        tables = {t.lower(): Table.from_dict(t, v or {})
                  for t, v in (data.get("tables") or {}).items()}
        rels = [Relationship(left=str(r["left"]).lower(), right=str(r["right"]).lower(),
                             cardinality=str(r.get("cardinality", "many_to_one")),
                             avg_children=r.get("avg_children"))
                for r in data.get("relationships", [])]
        return cls(tables=tables, relationships=rels)

    def relationship(self, a: str, b: str) -> Relationship | None:
        for r in self.relationships:
            if (r.left, r.right) == (a, b):
                return r
            if (r.left, r.right) == (b, a):
                # Reverse direction flips one_to_many <-> many_to_one.
                flip = {"one_to_many": "many_to_one", "many_to_one": "one_to_many"}
                return Relationship(a, b, flip.get(r.cardinality, r.cardinality),
                                    r.avg_children)
        return None


@dataclass
class Policy:
    max_rows_returned: int = 1000          # LIMIT injected / capped at this
    max_estimated_scan_rows: int = 5_000_000
    max_estimated_output_rows: int = 1_000_000
    require_tenant_predicate: bool = False
    tenant_column: str = "tenant_id"
    block_pii: bool = True                 # columns tagged pii/secret
    allow_select_star: bool = False
    unknown_table: str = "block"           # block | warn (only when schema given)
    denied_columns: list[str] = field(default_factory=list)  # name substrings
    denied_functions: list[str] = field(default_factory=lambda: [
        "pg_sleep", "sleep", "benchmark", "load_file", "xp_cmdshell",
        "dblink", "pg_read_file", "lo_export", "copy", "get_lock"])

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "Policy":
        if not data:
            return cls()
        known = {f for f in cls.__dataclass_fields__}  # type: ignore[attr-defined]
        return cls(**{k: v for k, v in data.items() if k in known})


@dataclass
class Finding:
    code: str
    severity: Severity
    message: str
    suggestion: str = ""

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["severity"] = self.severity.value
        return d


@dataclass
class Estimate:
    scanned_rows: float = 0.0
    output_rows: float = 0.0
    fanout: float = 1.0
    assumptions: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {"scanned_rows": round(self.scanned_rows),
                "output_rows": round(self.output_rows),
                "fanout": round(self.fanout, 2),
                "assumptions": self.assumptions}


@dataclass
class Verdict:
    decision: Decision
    score: int
    findings: list[Finding]
    estimate: Estimate
    rewritten_sql: str | None
    tables: list[str] = field(default_factory=list)

    @property
    def blocked(self) -> bool:
        return self.decision is Decision.BLOCK

    def to_dict(self) -> dict[str, Any]:
        return {"decision": self.decision.value, "score": self.score,
                "tables": self.tables,
                "findings": [f.to_dict() for f in self.findings],
                "estimate": self.estimate.to_dict(),
                "rewritten_sql": self.rewritten_sql}
