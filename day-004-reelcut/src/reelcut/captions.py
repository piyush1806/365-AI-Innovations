"""Animated word-by-word captions as ASS (libass) + SRT export.

ASS karaoke tags (\\k) give the Submagic-style per-word highlight with
zero extra rendering code — FFmpeg's `ass` filter does the animation.
Three presets; safe-zone margins keep text clear of Reels/Shorts UI.
Devanagari is never upper-cased (no case) and keeps its own font stack.
"""
from __future__ import annotations

from .fillers import script_of
from .models import CaptionChunk

# ASS colours are &HAABBGGRR. Presets: (font, size, primary, secondary,
# outline, outline_w, bold, uppercase_latin)
PRESETS: dict[str, dict] = {
    # primary = already-spoken/highlighted, secondary = upcoming (karaoke)
    "bold": dict(font="Arial Black", size=64, primary="&H0000D7FF",
                 secondary="&H00FFFFFF", outline="&H00000000", outline_w=5,
                 bold=-1, upper=True),          # yellow highlight, white rest
    "pop": dict(font="Arial Black", size=72, primary="&H0000FF7F",
                secondary="&H00FFFFFF", outline="&H00000000", outline_w=6,
                bold=-1, upper=True),           # green highlight, bigger
    "clean": dict(font="Arial", size=48, primary="&H00FFFFFF",
                  secondary="&H00B0B0B0", outline="&H00000000", outline_w=3,
                  bold=-1, upper=False),        # sentence case, subtle
}
DEVANAGARI_FONT = "Noto Sans Devanagari"


def _ass_time(seconds: float) -> str:
    seconds = max(0.0, seconds)
    h = int(seconds // 3600)
    m = int(seconds % 3600 // 60)
    s = seconds % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}")


def _display(text: str, upper: bool) -> str:
    # Uppercase Latin only; Devanagari has no case and must pass through.
    if upper and script_of(text) == "latin":
        return text.upper()
    return text


def to_ass(chunks: list[CaptionChunk], width: int = 1080, height: int = 1920,
           style: str = "bold") -> str:
    if style not in PRESETS:
        raise ValueError(f"unknown caption style {style!r}; choose {sorted(PRESETS)}")
    p = PRESETS[style]
    margin_v = int(height * 0.16)   # above Reels/Shorts bottom UI
    margin_lr = int(width * 0.08)
    lines = [
        "[Script Info]",
        "Title: ReelCut captions",
        "ScriptType: v4.00+",
        f"PlayResX: {width}",
        f"PlayResY: {height}",
        "WrapStyle: 2",
        "",
        "[V4+ Styles]",
        ("Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
         "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
         "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
         "Alignment, MarginL, MarginR, MarginV, Encoding"),
        (f"Style: ReelCut,{p['font']},{p['size']},{p['primary']},"
         f"{p['secondary']},{p['outline']},&H64000000,{p['bold']},0,0,0,"
         f"100,100,0,0,1,{p['outline_w']},1,2,{margin_lr},{margin_lr},"
         f"{margin_v},1"),
        (f"Style: ReelCutDev,{DEVANAGARI_FONT},{p['size']},{p['primary']},"
         f"{p['secondary']},{p['outline']},&H64000000,{p['bold']},0,0,0,"
         f"100,100,0,0,1,{p['outline_w']},1,2,{margin_lr},{margin_lr},"
         f"{margin_v},1"),
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    for chunk in chunks:
        parts: list[str] = []
        for i, word in enumerate(chunk.words):
            # Karaoke duration in centiseconds until the next word starts.
            nxt = chunk.words[i + 1].start if i + 1 < len(chunk.words) else word.end
            cs = max(1, round((nxt - word.start) * 100))
            gap = ""
            if i > 0:
                gap_cs = round(max(0.0, word.start - chunk.words[i - 1].end) * 100)
                if gap_cs > 0:
                    parts.append(f"{{\\k{gap_cs}}} ")
            font_tag = (f"{{\\fn{DEVANAGARI_FONT}}}"
                        if script_of(word.text) in ("devanagari", "mixed") else "")
            parts.append(f"{{\\k{cs}}}{font_tag}"
                         f"{_escape(_display(word.text, p['upper']))}")
            _ = gap
        style_name = ("ReelCutDev" if script_of(chunk.text) == "devanagari"
                      else "ReelCut")
        lines.append(
            f"Dialogue: 0,{_ass_time(chunk.start)},{_ass_time(chunk.end)},"
            f"{style_name},,0,0,0,,{''.join(parts)}")
    return "\n".join(lines) + "\n"


def _srt_time(seconds: float) -> str:
    seconds = max(0.0, seconds)
    h = int(seconds // 3600)
    m = int(seconds % 3600 // 60)
    s = int(seconds % 60)
    ms = round((seconds - int(seconds)) * 1000)
    if ms == 1000:
        s, ms = s + 1, 0
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def to_srt(chunks: list[CaptionChunk]) -> str:
    blocks = []
    for i, chunk in enumerate(chunks, 1):
        blocks.append(f"{i}\n{_srt_time(chunk.start)} --> "
                      f"{_srt_time(chunk.end)}\n{chunk.text}\n")
    return "\n".join(blocks)
