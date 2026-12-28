from __future__ import annotations
from dataclasses import dataclass, field, asdict
from typing import Any

@dataclass
class FrameScore:
    path: str
    timestamp: float | None
    score: float
    sharpness: float
    exposure: float
    contrast: float
    saturation: float
    text_space_side: str          # left | right | bottom
    text_space: float              # 0..1, higher = calmer area for text
    rejected: str | None = None
    def to_dict(self) -> dict[str, Any]: return asdict(self)

@dataclass
class Hook:
    text: str
    score: float
    reasons: list[str] = field(default_factory=list)
    source: str = ""
    def to_dict(self) -> dict[str, Any]: return asdict(self)

@dataclass
class Audit:
    variant: str
    width: int
    height: int
    file_bytes: int
    words: int
    title_overlap: float           # 0..1 share of hook words already in title
    text_height_ratio: float       # cap-height proxy vs canvas height
    readable_at_160px: bool
    timestamp_safe: bool           # text avoids bottom-right duration badge
    contrast_ratio: float
    score: float
    warnings: list[str] = field(default_factory=list)
    def to_dict(self) -> dict[str, Any]: return asdict(self)
