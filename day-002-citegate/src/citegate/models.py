"""Core data models for CiteGate. Stdlib-only."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any


class ClaimStatus(str, Enum):
    SUPPORTED = "supported"
    WEAKLY_SUPPORTED = "weakly_supported"
    UNSUPPORTED = "unsupported"
    CONTRADICTED = "contradicted"
    MISSING_CITATION = "missing_citation"      # cited id not in retrieved chunks
    UNCITED = "uncited"                        # factual claim, no citation at all
    NOT_A_CLAIM = "not_a_claim"                # question / greeting / disclaimer


class GateVerdict(str, Enum):
    PASS = "pass"
    WARN = "warn"
    BLOCK = "block"


@dataclass(frozen=True)
class Chunk:
    """One retrieved chunk the answer was allowed to cite."""
    id: str
    text: str
    source: str = ""          # e.g. document title / URL, for audit display only
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.id or not self.id.strip():
            raise ValueError("Chunk.id must be non-empty")
        if not self.text or not self.text.strip():
            raise ValueError(f"Chunk {self.id!r} has empty text")


@dataclass
class ClaimVerdict:
    sentence: str
    status: ClaimStatus
    citations: list[str] = field(default_factory=list)
    support_score: float = 0.0                 # 0..1 containment vs best cited chunk
    best_cited_chunk: str | None = None
    supported_elsewhere_by: str | None = None  # uncited chunk that would support it
    reasons: list[str] = field(default_factory=list)
    judge_label: str | None = None
    judge_rationale: str | None = None


@dataclass(frozen=True)
class Policy:
    """Gate policy. Defaults are strict enough for customer-facing RAG."""
    min_supported_ratio: float = 0.8     # supported / factual claims needed to pass
    block_on_contradicted: bool = True
    block_on_missing_citation: bool = True
    max_unsupported: int = 0             # unsupported+uncited tolerated before block
    require_citations: bool = True
    repair_mode: str = "strip"           # "strip" | "annotate" | "none"
    judge_failure: str = "fallback"      # "fallback" (deterministic) | "block"

    def __post_init__(self) -> None:
        if not 0.0 <= self.min_supported_ratio <= 1.0:
            raise ValueError("min_supported_ratio must be in [0, 1]")
        if self.repair_mode not in {"strip", "annotate", "none"}:
            raise ValueError("repair_mode must be strip|annotate|none")
        if self.judge_failure not in {"fallback", "block"}:
            raise ValueError("judge_failure must be fallback|block")


@dataclass
class VerificationReport:
    verdict: GateVerdict
    claims: list[ClaimVerdict]
    repaired_answer: str
    supported_ratio: float
    counts: dict[str, int]
    judge_errors: list[str] = field(default_factory=list)

    @property
    def factual_claims(self) -> list[ClaimVerdict]:
        return [c for c in self.claims if c.status is not ClaimStatus.NOT_A_CLAIM]

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["verdict"] = self.verdict.value
        for c in d["claims"]:
            c["status"] = c["status"].value if isinstance(c["status"], ClaimStatus) else c["status"]
        return d
