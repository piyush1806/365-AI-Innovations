"""Compose thumbnail variants from a real frame + hook text (Pillow).

Layout rules encoded here:
- text sits in the calm region the frame scorer found;
- text never enters the bottom-right duration-badge zone;
- one accent word, heavy stroke, scrim behind text for contrast;
- 1920x1080 (above YouTube's 1280x720 A/B floor) and 1080x1920 cover.
"""
from __future__ import annotations
import os
from pathlib import Path
from PIL import Image, ImageDraw, ImageEnhance, ImageFont

FONT_CANDIDATES = [
    os.environ.get("HOOKFRAME_FONT", ""),
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
]
ACCENTS = [(255, 209, 0), (255, 90, 60), (64, 224, 255)]  # yellow, coral, cyan


def _font(size: int) -> ImageFont.FreeTypeFont:
    for p in FONT_CANDIDATES:
        if p and Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default(size=size)  # Pillow >=10.1


def _cover_crop(img: Image.Image, w: int, h: int) -> Image.Image:
    scale = max(w / img.width, h / img.height)
    img = img.resize((round(img.width * scale), round(img.height * scale)),
                     Image.LANCZOS)
    x, y = (img.width - w) // 2, (img.height - h) // 2
    return img.crop((x, y, x + w, y + h))


def _wrap(draw, words, font, max_w):
    lines, cur = [], ""
    for word in words:
        trial = f"{cur} {word}".strip()
        if draw.textlength(trial, font=font) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur); cur = word
    if cur:
        lines.append(cur)
    return lines


def render_variant(frame: Path, hook: str, out: Path, side: str = "left",
                   size: tuple[int, int] = (1920, 1080), accent_idx: int = 0,
                   badge_safe: bool = True) -> dict:
    """Render one variant; returns layout facts the audit needs."""
    w, h = size
    img = _cover_crop(Image.open(frame).convert("RGB"), w, h)
    img = ImageEnhance.Color(img).enhance(1.15)
    img = ImageEnhance.Contrast(img).enhance(1.06)
    vertical = h > w
    # text block geometry (badge-safe: keep clear of bottom-right 22% x 14%)
    if vertical:
        box = (int(w * 0.06), int(h * 0.58), int(w * 0.94), int(h * 0.82))
    elif side == "right":
        box = (int(w * 0.52), int(h * 0.14), int(w * 0.96), int(h * 0.80))
    elif side == "bottom":
        box = (int(w * 0.05), int(h * 0.52), int(w * 0.72), int(h * 0.94))
    else:  # left
        box = (int(w * 0.04), int(h * 0.14), int(w * 0.58), int(h * 0.86))
    # scrim
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    pad = int(w * 0.02)
    od.rounded_rectangle([box[0] - pad, box[1] - pad, box[2] + pad, box[3] + pad],
                         radius=int(w * 0.02), fill=(0, 0, 0, 120))
    img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
    draw = ImageDraw.Draw(img)
    words = hook.split()
    # fit font: largest size whose wrapped block fits the box
    font_size = int(h * 0.20)
    while font_size > 24:
        font = _font(font_size)
        lines = _wrap(draw, words, font, box[2] - box[0])
        if len(lines) * font_size * 1.08 <= box[3] - box[1]:
            break
        font_size = int(font_size * 0.9)
    font = _font(font_size)
    lines = _wrap(draw, words, font, box[2] - box[0])
    accent = ACCENTS[accent_idx % len(ACCENTS)]
    # accent = number word if present, else longest word
    accent_word = next((x for x in words if any(c.isdigit() for c in x)),
                       max(words, key=len) if words else "")
    y = box[1]
    for line in lines:
        x = box[0]
        for word in line.split():
            colour = accent if word == accent_word else (255, 255, 255)
            draw.text((x, y), word, font=font, fill=colour,
                      stroke_width=max(3, font_size // 14), stroke_fill=(0, 0, 0))
            x += draw.textlength(word + " ", font=font)
        y += int(font_size * 1.08)
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, quality=90)
    badge_zone = (int(w * 0.78), int(h * 0.86), w, h)
    text_box = (box[0], box[1], box[2], min(y, box[3]))
    overlaps_badge = not (text_box[2] <= badge_zone[0] or text_box[3] <= badge_zone[1])
    return {"path": str(out), "width": w, "height": h, "font_size": font_size,
            "lines": lines, "text_box": text_box,
            "timestamp_safe": not overlaps_badge if badge_safe else True,
            "accent_word": accent_word}
