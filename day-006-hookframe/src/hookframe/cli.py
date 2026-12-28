from __future__ import annotations
import argparse, json, logging, sys
from pathlib import Path
from .hooks import extract_hooks
from .pipeline import build


def main(argv=None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    p = argparse.ArgumentParser(prog="hookframe",
        description="Real-frame thumbnails: mined hooks, scored frames, audited A/B variants. No synthetic face, no upload.")
    sub = p.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="video/images + transcript -> thumbnail variants")
    b.add_argument("video", nargs="?", type=Path)
    b.add_argument("--images", nargs="*", type=Path, default=None)
    b.add_argument("--transcript", type=Path, help="plain-text transcript file")
    b.add_argument("--title", default="")
    b.add_argument("--out", type=Path, default=Path("hookframe-out"))
    b.add_argument("--variants", type=int, default=3)
    h = sub.add_parser("hooks", help="mine hook text from a transcript")
    h.add_argument("transcript", type=Path)
    h.add_argument("--title", default="")
    args = p.parse_args(argv)
    if args.cmd == "hooks":
        hooks = extract_hooks(args.transcript.read_text(encoding="utf-8"), args.title)
        print(json.dumps([x.to_dict() for x in hooks], indent=2, ensure_ascii=False))
        return 0
    transcript = args.transcript.read_text(encoding="utf-8") if args.transcript else ""
    try:
        manifest = build(video=args.video, images=args.images, transcript=transcript,
                         title=args.title, out_dir=args.out, variants=args.variants)
    except (ValueError, RuntimeError, FileNotFoundError) as e:
        print(f"error: {e}", file=sys.stderr); return 2
    for v in manifest["variants"]:
        a = v["audit"]
        print(f"{v['file']}: hook={v['hook']['text']!r} audit={a['score']}/100 "
              f"readable160={a['readable_at_160px']} badge_safe={a['timestamp_safe']}"
              + (f" warnings={a['warnings']}" if a["warnings"] else ""))
    print(f"manifest: {args.out / 'manifest.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
