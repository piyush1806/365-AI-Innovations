"""Frame extraction (FFmpeg) and deterministic frame scoring (Pillow).

Scores what a thumbnail frame needs: sharpness, sane exposure, contrast,
colour, and a calm region where text can sit without fighting the subject.
No face recognition and no synthetic faces: the frame is the creator's own.
"""
from __future__ import annotations
import logging, math, shutil, subprocess
from pathlib import Path
from PIL import Image, ImageFilter, ImageStat
from .models import FrameScore

log = logging.getLogger("hookframe.frames")


def extract_frames(video: Path, out_dir: Path, every_seconds: float = 2.0,
                   max_frames: int = 60) -> list[tuple[Path, float]]:
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("ffmpeg not found on PATH; install FFmpeg or pass --images")
    out_dir.mkdir(parents=True, exist_ok=True)
    pattern = out_dir / "frame_%05d.jpg"
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(video),
           "-vf", f"fps=1/{every_seconds}", "-frames:v", str(max_frames),
           "-q:v", "3", str(pattern)]
    log.info("extracting frames: %s", " ".join(cmd))
    subprocess.run(cmd, check=True, capture_output=True, text=True)
    frames = sorted(out_dir.glob("frame_*.jpg"))
    if not frames:
        raise RuntimeError(f"no frames extracted from {video}")
    return [(p, round(i * every_seconds, 2)) for i, p in enumerate(frames)]


def _edge_density(gray: Image.Image, box) -> float:
    crop = gray.crop(box).filter(ImageFilter.FIND_EDGES)
    return ImageStat.Stat(crop).mean[0] / 255.0


def score_frame(path: Path, timestamp: float | None = None) -> FrameScore:
    img = Image.open(path).convert("RGB")
    small = img.copy(); small.thumbnail((320, 320))
    gray = small.convert("L")
    stat = ImageStat.Stat(gray)
    mean, std = stat.mean[0], stat.stddev[0]
    edges = gray.filter(ImageFilter.FIND_EDGES)
    sharpness = min(1.0, ImageStat.Stat(edges).stddev[0] / 40.0)
    exposure = max(0.0, 1.0 - abs(mean - 128) / 128.0)
    contrast = min(1.0, std / 64.0)
    hsv = small.convert("HSV")
    saturation = ImageStat.Stat(hsv.getchannel("S")).mean[0] / 255.0
    w, h = gray.size
    regions = {
        "left": (0, 0, int(w * 0.45), h),
        "right": (int(w * 0.55), 0, w, h),
        "bottom": (0, int(h * 0.62), w, h),
    }
    calm = {k: 1.0 - min(1.0, _edge_density(gray, box) * 3) for k, box in regions.items()}
    side = max(calm, key=calm.get)
    rejected = None
    if mean < 18:
        rejected = "near-black frame"
    elif mean > 242:
        rejected = "blown-out frame"
    elif sharpness < 0.08:
        rejected = "too blurry / transition frame"
    score = (0.34 * sharpness + 0.20 * exposure + 0.18 * contrast
             + 0.10 * min(1.0, saturation * 1.6) + 0.18 * calm[side])
    if rejected:
        score *= 0.2
    return FrameScore(str(path), timestamp, round(score, 4), round(sharpness, 4),
                      round(exposure, 4), round(contrast, 4), round(saturation, 4),
                      side, round(calm[side], 4), rejected)


def rank_frames(candidates: list[tuple[Path, float | None]], top: int = 3,
                min_gap_seconds: float = 3.0) -> list[FrameScore]:
    """Top frames with temporal diversity, so A/B variants actually differ."""
    scored = sorted((score_frame(p, t) for p, t in candidates),
                    key=lambda f: -f.score)
    picked: list[FrameScore] = []
    for f in scored:
        if f.rejected and picked:
            continue
        if f.timestamp is not None and any(
                p.timestamp is not None and abs(p.timestamp - f.timestamp) < min_gap_seconds
                for p in picked):
            continue
        picked.append(f)
        if len(picked) >= top:
            break
    return picked
