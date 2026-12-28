"""Pre-upload audit: the checks paid generators skip.

Readability is simulated at 160px wide (a phone-feed thumbnail), title
duplication is measured, the duration-badge zone is checked, and file
size/dimensions are verified against current platform floors.
"""
from __future__ import annotations
from pathlib import Path
from PIL import Image, ImageStat
from .hooks import title_overlap
from .models import Audit


def _luminance(rgb) -> float:
    def f(c):
        c = c / 255.0
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = rgb[:3]
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def audit_variant(path: Path, hook: str, title: str, layout: dict) -> Audit:
    img = Image.open(path).convert("RGB")
    w, h = img.size
    words = len(hook.split())
    overlap = title_overlap(hook, title)
    text_h = layout["font_size"] / h
    # at 160px wide, cap height must stay >= ~7px to read on a phone feed
    readable = (160 / w) * layout["font_size"] >= 7 and words <= 5
    # contrast: white text vs mean luminance inside the text box (scrimmed)
    box = layout["text_box"]
    region = img.crop((box[0], box[1], max(box[0] + 1, box[2]), max(box[1] + 1, box[3])))
    mean = tuple(ImageStat.Stat(region).mean[:3])
    contrast = (1.05) / (_luminance(mean) + 0.05)
    warnings = []
    if words > 4:
        warnings.append(f"{words} words: thumbnails read best at <=4")
    if overlap > 0.5:
        warnings.append("hook mostly repeats the title; make it complement instead")
    if not layout["timestamp_safe"]:
        warnings.append("text enters bottom-right duration-badge zone")
    if not readable:
        warnings.append("text too small to read at 160px phone-feed size")
    if w < 1280 and w > h:
        warnings.append("below 1280px: YouTube A/B tests downscale all variants")
    size_bytes = path.stat().st_size
    if size_bytes > 50 * 1024 * 1024:
        warnings.append("over YouTube's 50MB thumbnail limit")
    score = 100.0
    score -= 25 * overlap
    score -= 0 if readable else 25
    score -= 0 if layout["timestamp_safe"] else 20
    score -= max(0, words - 4) * 6
    score -= 0 if contrast >= 4.5 else 10
    return Audit(path.name, w, h, size_bytes, words, round(overlap, 3),
                 round(text_h, 3), readable, layout["timestamp_safe"],
                 round(contrast, 2), round(max(0.0, score), 1), warnings)
