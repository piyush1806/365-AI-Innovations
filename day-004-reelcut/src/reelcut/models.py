"""Core data models for ReelCut. Stdlib only."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class Word:
    """One transcribed word with timestamps in seconds (source timeline)."""

    text: str
    start: float
    end: float
    confidence: float | None = None

    def __post_init__(self) -> None:
        if not self.text.strip():
            raise ValueError("word text must not be empty")
        if self.start < 0:
            raise ValueError(f"word start must be >= 0, got {self.start}")
        if self.end < self.start:
            raise ValueError(f"word end {self.end} before start {self.start}")

    @property
    def duration(self) -> float:
        return self.end - self.start

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Word":
        # Accept faster-whisper / WhisperX shapes: word|text, start, end, score|probability
        text = d.get("text", d.get("word", ""))
        conf = d.get("confidence", d.get("score", d.get("probability")))
        return cls(text=str(text).strip(), start=float(d["start"]),
                   end=float(d["end"]),
                   confidence=float(conf) if conf is not None else None)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class KeepRange:
    """A slice of the source timeline that survives the edit."""

    start: float
    end: float

    @property
    def duration(self) -> float:
        return self.end - self.start

    def to_dict(self) -> dict[str, Any]:
        return {"start": round(self.start, 3), "end": round(self.end, 3),
                "duration": round(self.duration, 3)}


@dataclass
class CaptionChunk:
    """2-5 words shown together; word timings are on the OUTPUT timeline."""

    words: list[Word]
    style: str = "bold"

    @property
    def start(self) -> float:
        return self.words[0].start

    @property
    def end(self) -> float:
        return self.words[-1].end

    @property
    def text(self) -> str:
        return " ".join(w.text for w in self.words)

    def to_dict(self) -> dict[str, Any]:
        return {"start": round(self.start, 3), "end": round(self.end, 3),
                "text": self.text,
                "words": [w.to_dict() for w in self.words]}


@dataclass
class EditConfig:
    """Tuning knobs. Defaults favour natural speech over maximal cutting."""

    max_pause: float = 0.45        # silence longer than this is tightened
    keep_pause: float = 0.18       # pause retained after tightening (breath)
    breath_pad: float = 0.08       # padding kept around speech edges
    min_keep: float = 0.12         # drop keep-ranges shorter than this
    remove_fillers: bool = True
    aggressive_fillers: bool = False  # also cut like/basically/matlab/toh...
    remove_repeats: bool = True    # stutter: "the the" -> one "the"
    language: str = "auto"         # auto | en | hi | hinglish
    caption_style: str = "bold"    # bold | pop | clean
    max_words_per_caption: int = 4
    max_caption_chars: int = 28
    reframe: str = "crop"          # crop | blur-pad | fit | none
    width: int = 1080
    height: int = 1920
    loudnorm: bool = False
    crf: int = 18
    preset: str = "medium"

    def __post_init__(self) -> None:
        if self.max_pause <= 0 or self.keep_pause < 0:
            raise ValueError("pause settings must be positive / non-negative")
        if self.keep_pause > self.max_pause:
            raise ValueError("keep_pause must be <= max_pause")
        if self.caption_style not in ("bold", "pop", "clean"):
            raise ValueError(f"unknown caption_style {self.caption_style!r}")
        if self.reframe not in ("crop", "blur-pad", "fit", "none"):
            raise ValueError(f"unknown reframe {self.reframe!r}")
        if self.language not in ("auto", "en", "hi", "hinglish"):
            raise ValueError(f"unknown language {self.language!r}")
        if self.max_words_per_caption < 1:
            raise ValueError("max_words_per_caption must be >= 1")
        if self.width <= 0 or self.height <= 0 or self.width % 2 or self.height % 2:
            raise ValueError("width/height must be positive even numbers (H.264)")


@dataclass
class EditPlan:
    """The full, inspectable edit decision. Nothing renders without a plan."""

    source_duration: float
    keep_ranges: list[KeepRange]
    kept_words: list[Word]           # source timeline, fillers removed
    output_words: list[Word]         # remapped onto the cut timeline
    captions: list[CaptionChunk]
    removed_fillers: list[Word] = field(default_factory=list)
    config: EditConfig = field(default_factory=EditConfig)
    warnings: list[str] = field(default_factory=list)

    @property
    def output_duration(self) -> float:
        return sum(r.duration for r in self.keep_ranges)

    @property
    def removed_seconds(self) -> float:
        return max(0.0, self.source_duration - self.output_duration)

    def summary(self) -> dict[str, Any]:
        return {
            "source_duration": round(self.source_duration, 3),
            "output_duration": round(self.output_duration, 3),
            "removed_seconds": round(self.removed_seconds, 3),
            "removed_pct": round(100 * self.removed_seconds / self.source_duration, 1)
            if self.source_duration else 0.0,
            "keep_ranges": len(self.keep_ranges),
            "fillers_removed": len(self.removed_fillers),
            "filler_texts": [w.text for w in self.removed_fillers],
            "captions": len(self.captions),
            "warnings": self.warnings,
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "summary": self.summary(),
            "keep_ranges": [r.to_dict() for r in self.keep_ranges],
            "captions": [c.to_dict() for c in self.captions],
            "config": asdict(self.config),
        }
