"""Core data models. Stdlib only so the audit runs anywhere, offline."""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from enum import Enum


class Severity(str, Enum):
    BLOCKER = "blocker"   # fix before publishing
    WARNING = "warning"   # likely to draw a flag / brand objection
    INFO = "info"


class MaterialConnection(str, Enum):
    NONE = "none"                    # genuine purchase, no brand tie
    PAID = "paid"
    FREE_PRODUCT = "free_product"    # incl. unsolicited gifts
    AFFILIATE = "affiliate"
    DISCOUNT = "discount"
    TRIP_OR_EVENT = "trip_or_event"
    EMPLOYEE = "employee"
    FAMILY = "family"
    BARTER = "barter"


@dataclass
class Segment:
    start: float
    end: float
    text: str

    def __post_init__(self):
        if self.end < self.start:
            raise ValueError(f"segment end {self.end} < start {self.start}")


@dataclass
class Draft:
    """One unpublished post/reel/video draft."""
    caption: str = ""
    segments: list[Segment] = field(default_factory=list)  # transcript, timestamped
    duration_s: float | None = None
    platform: str = "instagram"          # instagram | youtube | generic
    material_connection: MaterialConnection = MaterialConnection.NONE
    brand_names: list[str] = field(default_factory=list)
    platform_paid_label: bool = False    # platform's own paid-partnership tag set
    on_screen_label_seconds: float = 0.0  # how long an ad label is burned in
    category: str = "general"            # general | finance | health | gaming

    @property
    def effective_duration(self) -> float:
        if self.duration_s:
            return self.duration_s
        return max((s.end for s in self.segments), default=0.0)

    @property
    def transcript(self) -> str:
        return " ".join(s.text for s in self.segments)


@dataclass
class Finding:
    rule_id: str
    severity: Severity
    title: str
    evidence: str
    fix: str
    start: float | None = None
    end: float | None = None

    def to_dict(self) -> dict:
        d = asdict(self)
        d["severity"] = self.severity.value
        return d


@dataclass
class AuditResult:
    score: int                 # 0-100, transparent deductions
    verdict: str               # publish | fix_first | hold
    findings: list[Finding]
    disclosure_plan: dict
    bleep_ranges: list[dict]
    corrected_caption: str
    disclaimer: str = ("Screening aid only, not legal advice. Rules summarised from "
                       "ASCI influencer guidelines; verify against the current text.")

    def to_dict(self) -> dict:
        return {
            "score": self.score,
            "verdict": self.verdict,
            "findings": [f.to_dict() for f in self.findings],
            "disclosure_plan": self.disclosure_plan,
            "bleep_ranges": self.bleep_ranges,
            "corrected_caption": self.corrected_caption,
            "disclaimer": self.disclaimer,
        }
