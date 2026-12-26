"""End-to-end pipeline: transcribe/load -> plan -> captions -> render."""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path

from .captions import to_ass, to_srt
from .models import EditConfig, EditPlan, Word
from .planner import plan_edit
from .render import probe_duration, render
from .transcribe import load_transcript_json, transcribe_faster_whisper

log = logging.getLogger("reelcut.pipeline")


@dataclass
class PipelineResult:
    plan: EditPlan
    ass_path: Path | None
    srt_path: Path | None
    plan_path: Path | None
    output_path: Path | None  # None on dry-run


def run(input_path: str | Path, output_path: str | Path | None = None,
        transcript_path: str | Path | None = None,
        words: list[Word] | None = None,
        config: EditConfig | None = None,
        model_size: str = "small", workdir: str | Path | None = None,
        dry_run: bool = False, burn_captions: bool = True) -> PipelineResult:
    """One command in, finished reel out. Dry-run writes plan+captions only."""
    cfg = config or EditConfig()
    inp = Path(input_path)
    if words is None:
        if transcript_path:
            words = load_transcript_json(transcript_path)
        else:
            words = transcribe_faster_whisper(inp, model_size=model_size,
                                              language=cfg.language)
    duration = None
    if inp.exists():
        try:
            duration = probe_duration(inp)
        except Exception as exc:  # ffprobe optional for plan-only use
            log.warning("duration probe failed (%s); using last word end", exc)
    plan = plan_edit(words, source_duration=duration, config=cfg)

    out_dir = Path(workdir) if workdir else (
        Path(output_path).parent if output_path else Path("."))
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = Path(output_path).stem if output_path else inp.stem
    ass_path = out_dir / f"{stem}.ass"
    srt_path = out_dir / f"{stem}.srt"
    plan_path = out_dir / f"{stem}.plan.json"
    ass_path.write_text(to_ass(plan.captions, cfg.width, cfg.height,
                               cfg.caption_style), encoding="utf-8")
    srt_path.write_text(to_srt(plan.captions), encoding="utf-8")
    plan_path.write_text(json.dumps(plan.to_dict(), indent=2,
                                    ensure_ascii=False), encoding="utf-8")
    log.info("wrote %s, %s, %s", ass_path, srt_path, plan_path)

    rendered = None
    if not dry_run:
        if output_path is None:
            raise ValueError("output_path required unless dry_run=True")
        rendered = render(inp, output_path, plan,
                          ass_path if burn_captions else None)
    return PipelineResult(plan, ass_path, srt_path, plan_path, rendered)
