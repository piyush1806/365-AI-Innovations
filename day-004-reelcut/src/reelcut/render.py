"""FFmpeg command construction (pure, testable) + execution.

One filter_complex does everything in a single encode: trim/atrim each
keep-range, concat, reframe to 9:16, burn ASS captions, optional
loudnorm. Single-encode matters: chained re-encodes (the usual DIY
auto-editor -> captioner route) lose quality at every step.
"""
from __future__ import annotations

import json
import logging
import shutil
import subprocess
from pathlib import Path

from .models import EditConfig, EditPlan

log = logging.getLogger("reelcut.render")


class RenderError(RuntimeError):
    pass


def ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None


def probe_duration(path: str | Path) -> float:
    """Media duration in seconds via ffprobe. Raises RenderError."""
    if shutil.which("ffprobe") is None:
        raise RenderError("ffprobe not found on PATH — install FFmpeg")
    proc = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "json", str(path)], capture_output=True, text=True)
    if proc.returncode != 0:
        raise RenderError(f"ffprobe failed for {path}: {proc.stderr.strip()}")
    try:
        return float(json.loads(proc.stdout)["format"]["duration"])
    except (KeyError, ValueError, json.JSONDecodeError) as exc:
        raise RenderError(f"could not parse ffprobe output for {path}") from exc


def _escape_filter_path(path: str) -> str:
    # FFmpeg filter args: escape backslash, colon, quote, brackets.
    out = path.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")
    return out.replace("[", "\\[").replace("]", "\\]")


def reframe_filter(cfg: EditConfig) -> str | None:
    """Video filter fragment for 9:16 (or target) reframing, or None."""
    w, h = cfg.width, cfg.height
    if cfg.reframe == "none":
        return None
    if cfg.reframe == "crop":
        # Scale to cover, centre-crop. Speaker tracking is roadmap.
        return (f"scale={w}:{h}:force_original_aspect_ratio=increase,"
                f"crop={w}:{h}")
    if cfg.reframe == "fit":
        return (f"scale={w}:{h}:force_original_aspect_ratio=decrease,"
                f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:black")
    if cfg.reframe == "blur-pad":
        # Handled specially in build_filter (needs split); see below.
        return "BLUR_PAD"
    raise ValueError(cfg.reframe)  # EditConfig validates earlier


def build_filter(plan: EditPlan, ass_path: str | None = None) -> str:
    cfg = plan.config
    parts: list[str] = []
    n = len(plan.keep_ranges)
    for i, r in enumerate(plan.keep_ranges):
        parts.append(f"[0:v]trim=start={r.start:.3f}:end={r.end:.3f},"
                     f"setpts=PTS-STARTPTS[v{i}]")
        parts.append(f"[0:a]atrim=start={r.start:.3f}:end={r.end:.3f},"
                     f"asetpts=PTS-STARTPTS[a{i}]")
    concat_in = "".join(f"[v{i}][a{i}]" for i in range(n))
    parts.append(f"{concat_in}concat=n={n}:v=1:a=1[vcat][acat]")

    vlabel, alabel = "vcat", "acat"
    rf = reframe_filter(cfg)
    if rf == "BLUR_PAD":
        w, h = cfg.width, cfg.height
        parts.append(f"[{vlabel}]split[bg][fg]")
        parts.append(f"[bg]scale={w}:{h}:force_original_aspect_ratio=increase,"
                     f"crop={w}:{h},boxblur=20:5[bgb]")
        parts.append(f"[fg]scale={w}:{h}:force_original_aspect_ratio=decrease[fgs]")
        parts.append("[bgb][fgs]overlay=(W-w)/2:(H-h)/2[vref]")
        vlabel = "vref"
    elif rf:
        parts.append(f"[{vlabel}]{rf}[vref]")
        vlabel = "vref"
    if ass_path:
        parts.append(f"[{vlabel}]ass='{_escape_filter_path(ass_path)}'[vcap]")
        vlabel = "vcap"
    parts.append(f"[{vlabel}]format=yuv420p[vout]")
    if cfg.loudnorm:
        parts.append(f"[{alabel}]loudnorm=I=-14:TP=-1.5:LRA=11[aout]")
    else:
        parts.append(f"[{alabel}]anull[aout]")
    return ";".join(parts)


def build_command(input_path: str, output_path: str, plan: EditPlan,
                  ass_path: str | None = None,
                  ffmpeg: str = "ffmpeg") -> list[str]:
    cfg = plan.config
    return [
        ffmpeg, "-y", "-i", input_path,
        "-filter_complex", build_filter(plan, ass_path),
        "-map", "[vout]", "-map", "[aout]",
        "-c:v", "libx264", "-preset", cfg.preset, "-crf", str(cfg.crf),
        "-c:a", "aac", "-b:a", "160k",
        "-movflags", "+faststart",
        output_path,
    ]


def render(input_path: str | Path, output_path: str | Path, plan: EditPlan,
           ass_path: str | Path | None = None) -> Path:
    """Run FFmpeg. Raises RenderError with the tail of stderr on failure."""
    if not ffmpeg_available():
        raise RenderError("ffmpeg not found on PATH — install FFmpeg "
                          "(https://ffmpeg.org/download.html)")
    if not Path(input_path).exists():
        raise RenderError(f"input not found: {input_path}")
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    cmd = build_command(str(input_path), str(output_path), plan,
                        str(ass_path) if ass_path else None)
    log.info("render: %s -> %s (%.1fs planned)", input_path, output_path,
             plan.output_duration)
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        tail = "\n".join(proc.stderr.strip().splitlines()[-15:])
        raise RenderError(f"ffmpeg failed (exit {proc.returncode}):\n{tail}")
    if not Path(output_path).exists() or Path(output_path).stat().st_size == 0:
        raise RenderError(f"ffmpeg reported success but {output_path} is missing/empty")
    return Path(output_path)
