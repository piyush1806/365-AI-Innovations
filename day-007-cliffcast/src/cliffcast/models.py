from __future__ import annotations
from dataclasses import dataclass, field, asdict

@dataclass
class Segment:
    start: float
    end: float
    text: str
    cuts: int = 0          # scene cuts inside segment (optional signal)
    energy_db: float | None = None  # mean audio energy, optional
    @property
    def duration(self) -> float:
        return max(0.1, self.end - self.start)
    def to_dict(self): return asdict(self)

@dataclass
class RetentionPoint:
    t: float
    pct: float  # 0..100 (values >100 kept: rewatch spikes are real)

@dataclass
class VideoHistory:
    video_id: str
    segments: list[Segment]
    retention: list[RetentionPoint]
    duration: float | None = None
    def total(self) -> float:
        return self.duration or (self.segments[-1].end if self.segments else 0.0)

@dataclass
class Fix:
    action: str
    risk_before: float
    risk_after: float
    @property
    def delta(self) -> float: return self.risk_before - self.risk_after
    def to_dict(self): return {**asdict(self), "delta": round(self.delta, 4)}

@dataclass
class RiskSegment:
    index: int
    start: float
    end: float
    text: str
    risk: float
    drivers: list[tuple[str, float]] = field(default_factory=list)
    fixes: list[Fix] = field(default_factory=list)
    def to_dict(self):
        return {"index": self.index, "start": self.start, "end": self.end,
                "text": self.text, "risk": round(self.risk, 4),
                "drivers": [[k, round(v, 4)] for k, v in self.drivers],
                "fixes": [f.to_dict() for f in self.fixes]}
