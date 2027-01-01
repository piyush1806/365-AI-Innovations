from __future__ import annotations
import argparse, json, logging, sys
from pathlib import Path
from .engine import analyze, render_markdown
from .ingest import load_comments, load_catalog
from .llm import polish_title
from .youtube_client import fetch_comments, YouTubeError

def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    p = argparse.ArgumentParser(prog="demandmine", description="Mine your own comments for next-video demand")
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("analyze"); a.add_argument("input"); a.add_argument("--catalog")
    a.add_argument("--top", type=int, default=10); a.add_argument("--threshold", type=float, default=0.30)
    a.add_argument("--out"); a.add_argument("--json", action="store_true")
    a.add_argument("--show-authors", action="store_true"); a.add_argument("--llm-titles", action="store_true")
    f = sub.add_parser("fetch"); f.add_argument("video_id"); f.add_argument("--pages", type=int, default=5)
    f.add_argument("--out", required=True)
    d = sub.add_parser("demo")
    args = p.parse_args(argv)
    try:
        if args.cmd == "fetch":
            comments = fetch_comments(args.video_id, max_pages=args.pages)
            rows = [{"text": c.text, "author": c.author, "likes": c.likes,
                     "published_at": c.published_at.isoformat() if c.published_at else None,
                     "video_id": c.video_id, "reply_count": c.reply_count} for c in comments]
            Path(args.out).write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"wrote {len(rows)} comments to {args.out}"); return 0
        if args.cmd == "demo":
            here = Path(__file__).resolve().parents[2] / "examples"
            comments = load_comments(here / "sample_comments.json")
            catalog = load_catalog(here / "catalog.json")
            report = analyze(comments, catalog)
            print(render_markdown(report)); return 0
        report = analyze(load_comments(args.input), load_catalog(args.catalog),
                         top_n=args.top, threshold=args.threshold, anonymize=not args.show_authors)
        if args.llm_titles:
            for b in report.briefs:
                b.title = polish_title(b.title, [e["text"] for e in b.evidence])
        text = json.dumps(report.to_dict(), ensure_ascii=False, indent=2) if args.json else render_markdown(report)
        if args.out:
            Path(args.out).write_text(text, encoding="utf-8"); print(f"wrote {args.out}")
        else:
            print(text)
        return 0
    except (OSError, ValueError, YouTubeError) as exc:
        print(f"error: {exc}", file=sys.stderr); return 2

if __name__ == "__main__":
    raise SystemExit(main())
