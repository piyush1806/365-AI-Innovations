from __future__ import annotations
import hashlib, json, logging
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone

log = logging.getLogger("calledit")

def _now() -> str:
    return datetime.now(timezone.utc).isoformat()

@dataclass
class Prediction:
    """A pre-publish call. Sealed at registration; cannot be edited after."""
    video_id: str
    title: str
    platform: str = "instagram"
    hook: str = ""
    variant: str = ""                      # e.g. thumbnail A / hook variant chosen
    p_outperform: float = 0.5              # P(views > rolling median of prior posts)
    predicted_views: float | None = None
    features: dict[str, float] = field(default_factory=dict)  # hook_score, cliff_risk, ...
    created_at: str = field(default_factory=_now)
    seal: str = ""

    def __post_init__(self):
        if not self.video_id.strip():
            raise ValueError("video_id is required")
        if not 0.0 <= self.p_outperform <= 1.0:
            raise ValueError("p_outperform must be in [0, 1]")
        for k, v in self.features.items():
            if not isinstance(v, (int, float)):
                raise ValueError(f"feature {k!r} must be numeric")
        if not self.seal:
            self.seal = self.compute_seal()

    def compute_seal(self) -> str:
        payload = {k: v for k, v in asdict(self).items() if k != "seal"}
        blob = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()
        return hashlib.sha256(blob).hexdigest()

    def verify_seal(self) -> bool:
        return self.seal == self.compute_seal()

@dataclass
class Outcome:
    video_id: str
    views: float
    likes: float = 0.0
    shares: float = 0.0
    comments: float = 0.0
    avg_retention_pct: float | None = None   # 0-100
    horizon_hours: float = 168.0             # default: 7 days
    recorded_at: str = field(default_factory=_now)

    def __post_init__(self):
        if self.views < 0:
            raise ValueError("views cannot be negative")
        if self.avg_retention_pct is not None and not 0 <= self.avg_retention_pct <= 100:
            raise ValueError("avg_retention_pct must be in [0, 100]")
        if self.horizon_hours <= 0:
            raise ValueError("horizon_hours must be positive")
