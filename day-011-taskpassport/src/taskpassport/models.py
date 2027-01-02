"""Data models for TaskPassport (dataclasses, stdlib-only)."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

RISK_TIERS = ("low", "medium", "high", "critical")


@dataclass
class ArgConstraint:
    """One deterministic constraint on a single tool-call argument.

    kind: allowlist | pattern | prefix | max_value | max_length |
          forbid_substrings. Unknown kinds fail closed (deny).
    """

    arg: str
    kind: str
    values: list[Any] | None = None          # allowlist
    pattern: str | None = None               # pattern (regex, fullmatch)
    prefix: str | None = None                # prefix (path/domain/...)
    max_value: float | None = None           # max_value (numeric)
    max_length: int | None = None            # max_length
    forbid_substrings: list[str] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {k: v for k, v in asdict(self).items() if v is not None}

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "ArgConstraint":
        # Accept "type" as an alias for "kind" in JSON payloads.
        d = dict(d)
        if "kind" not in d and "type" in d:
            d["kind"] = d.pop("type")
        known = {f for f in cls.__dataclass_fields__}  # type: ignore[attr-defined]
        return cls(**{k: v for k, v in d.items() if k in known})


@dataclass
class ToolGrant:
    """Permission to call one tool, within a resource/argument scope."""

    tool: str
    resource_patterns: list[str] = field(default_factory=lambda: ["*"])
    arg_constraints: list[ArgConstraint] = field(default_factory=list)
    max_calls: int | None = None
    risk: str = "low"

    def to_dict(self) -> dict[str, Any]:
        return {
            "tool": self.tool,
            "resource_patterns": list(self.resource_patterns),
            "arg_constraints": [c.to_dict() for c in self.arg_constraints],
            "max_calls": self.max_calls,
            "risk": self.risk,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "ToolGrant":
        return cls(
            tool=str(d["tool"]),
            resource_patterns=list(d.get("resource_patterns") or ["*"]),
            arg_constraints=[ArgConstraint.from_dict(c) for c in d.get("arg_constraints") or []],
            max_calls=d.get("max_calls"),
            risk=str(d.get("risk") or "low").lower(),
        )


@dataclass
class Passport:
    """A signed, expiring, per-task authorisation scope."""

    task_id: str
    task_text: str
    subject: str
    issued_at: float
    expires_at: float
    grants: list[ToolGrant] = field(default_factory=list)
    budget: int | None = None          # total allowed calls across grants
    nonce: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "task_text": self.task_text,
            "subject": self.subject,
            "issued_at": self.issued_at,
            "expires_at": self.expires_at,
            "grants": [g.to_dict() for g in self.grants],
            "budget": self.budget,
            "nonce": self.nonce,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Passport":
        return cls(
            task_id=str(d["task_id"]),
            task_text=str(d.get("task_text") or ""),
            subject=str(d.get("subject") or "agent"),
            issued_at=float(d.get("issued_at") or 0),
            expires_at=float(d.get("expires_at") or 0),
            grants=[ToolGrant.from_dict(g) for g in d.get("grants") or []],
            budget=d.get("budget"),
            nonce=str(d.get("nonce") or ""),
        )


@dataclass
class ToolCall:
    """A proposed MCP/agent tool call to be checked against a passport."""

    tool: str
    resource: str = ""
    args: dict[str, Any] = field(default_factory=dict)
    intent: str = ""                   # agent-stated purpose, for inspector

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "ToolCall":
        return cls(
            tool=str(d["tool"]),
            resource=str(d.get("resource") or ""),
            args=dict(d.get("args") or {}),
            intent=str(d.get("intent") or ""),
        )

    def describe(self) -> str:
        """Text the semantic inspector compares with the task text."""
        parts = [self.intent, self.tool.replace(".", " ").replace("_", " "), self.resource]
        parts += [f"{k} {v}" for k, v in self.args.items()]
        return " ".join(p for p in parts if p)


@dataclass
class Provenance:
    """Where a value was seen, and whether that source is trusted."""

    value: str
    source: str = "unknown"            # user_task | trusted_tool | untrusted_tool
    trusted: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Verdict:
    """Gate decision: allow | deny | needs_approval, with reason codes."""

    decision: str
    reasons: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    similarity: float | None = None
    task_id: str | None = None
    tool: str | None = None
    audit: dict[str, Any] = field(default_factory=dict)

    @property
    def allowed(self) -> bool:
        return self.decision == "allow"

    def to_dict(self) -> dict[str, Any]:
        return {
            "decision": self.decision,
            "allowed": self.allowed,
            "reasons": list(self.reasons),
            "warnings": list(self.warnings),
            "similarity": self.similarity,
            "task_id": self.task_id,
            "tool": self.tool,
            "audit": dict(self.audit),
        }
