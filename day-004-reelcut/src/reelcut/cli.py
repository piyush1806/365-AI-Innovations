"""ReelCut CLI.

  reelcut edit talk.mp4 -o reel.mp4                 # transcribe + cut + caption + 9:16
  reelcut edit talk.mp4 --transcript words.json -o reel.mp4
  reelcut plan words.json                           # inspect the edit, render nothing
  reelcut demo                                      # offline Hinglish demo plan
"""
from __future__ import annotations

import argparse
import json
import logging
import sys

from .captions import to_ass
from .models import EditConfig
from .pipeline import run
from .planner import plan_edit
from .transcribe import demo_words, load_transcript_json


def _config_from(args: argparse.Namespace) -> EditConfig:
    return EditConfig(
        max_pause=args.max_pause, keep_pause=args.keep_pause,
        remove_fillers=not args.keep_fillers,
        aggressive_fillers=args.aggressive,
        language=args.language, caption_style=args.style,
        reframe=args.reframe, loudnorm=args.loudnorm)


def _add_edit_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--max-pause", type=float, default=0.45)
    p.add_argument("--keep-pause", type=float, default=0.18)
    p.add_argument("--keep-fillers", action="store_true")
    p.add_argument("--aggressive", action="store_true",
                   help="also cut like/basically/matlab/toh (can eat meaning)")
    p.add_argument("--language", choices=["auto", "en", "hi", "hinglish"],
                   default="auto")
    p.add_argument("--style", choices=["bold", "pop", "clean"], default="bold")
    p.add_argument("--reframe", choices=["crop", "blur-pad", "fit", "none"],
                   default="crop")
    p.add_argument("--loudnorm", action="store_true",
                   help="normalise to -14 LUFS (Reels/Shorts target)")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="reelcut", description=__doc__)
    parser.add_argument("-v", "--verbose", action="store_true")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_edit = sub.add_parser("edit", help="full pipeline: cut+captions+9:16")
    p_edit.add_argument("input")
    p_edit.add_argument("-o", "--output", required=True)
    p_edit.add_argument("--transcript", help="word-timestamp JSON (skip Whisper)")
    p_edit.add_argument("--model", default="small",
                        help="faster-whisper size: tiny|base|small|medium|large-v3")
    p_edit.add_argument("--dry-run", action="store_true",
                        help="write plan/ASS/SRT only, render nothing")
    p_edit.add_argument("--no-burn", action="store_true",
                        help="export captions as sidecar only")
    _add_edit_args(p_edit)

    p_plan = sub.add_parser("plan", help="plan from transcript JSON, print JSON")
    p_plan.add_argument("transcript")
    p_plan.add_argument("--ass", action="store_true", help="print ASS instead")
    _add_edit_args(p_plan)

    p_demo = sub.add_parser("demo", help="offline Hinglish demo (no files needed)")
    _add_edit_args(p_demo)

    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(levelname)s %(name)s: %(message)s")
    try:
        cfg = _config_from(args)
        if args.cmd == "edit":
            result = run(args.input, args.output,
                         transcript_path=args.transcript, config=cfg,
                         model_size=args.model, dry_run=args.dry_run,
                         burn_captions=not args.no_burn)
            print(json.dumps(result.plan.summary(), indent=2, ensure_ascii=False))
            print(f"captions: {result.ass_path}  srt: {result.srt_path}  "
                  f"plan: {result.plan_path}")
            if result.output_path:
                print(f"rendered: {result.output_path}")
            else:
                print("dry-run: nothing rendered")
        elif args.cmd == "plan":
            plan = plan_edit(load_transcript_json(args.transcript), config=cfg)
            print(to_ass(plan.captions, cfg.width, cfg.height, cfg.caption_style)
                  if args.ass else
                  json.dumps(plan.to_dict(), indent=2, ensure_ascii=False))
        else:  # demo
            plan = plan_edit(demo_words(), source_duration=12.0, config=cfg)
            print(json.dumps(plan.summary(), indent=2, ensure_ascii=False))
            for c in plan.captions:
                print(f"[{c.start:5.2f}-{c.end:5.2f}] {c.text}")
    except (ValueError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
