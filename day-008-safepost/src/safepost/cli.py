"""CLI: safepost audit draft.json [--json] | safepost demo"""
from __future__ import annotations

import argparse
import json
import logging
import sys

from .audit import audit, render_markdown
from .models import Draft, MaterialConnection, Segment


def draft_from_dict(data: dict) -> Draft:
    return Draft(
        caption=data.get("caption", ""),
        segments=[Segment(**s) for s in data.get("segments", [])],
        duration_s=data.get("duration_s"),
        platform=data.get("platform", "instagram"),
        material_connection=MaterialConnection(data.get("material_connection", "none")),
        brand_names=data.get("brand_names", []),
        platform_paid_label=bool(data.get("platform_paid_label", False)),
        on_screen_label_seconds=float(data.get("on_screen_label_seconds", 0)),
        category=data.get("category", "general"),
    )


DEMO = {
    "caption": "Best protein ever!! Double your money wali scheme bhi link me "
               "hai #fitness #gym #collab",
    "duration_s": 45,
    "material_connection": "free_product",
    "brand_names": ["FitFuel"],
    "platform_paid_label": True,
    "on_screen_label_seconds": 2,
    "category": "health",
    "segments": [
        {"start": 0, "end": 6, "text": "FitFuel ne ye protein bheja tha, taste badhiya hai"},
        {"start": 6, "end": 14, "text": "yeh 100% safe hai, no side effects, guaranteed result milega"},
        {"start": 14, "end": 20, "text": "order ke liye mujhe call karo 9876543210 par"},
    ],
}


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(prog="safepost")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_audit = sub.add_parser("audit", help="audit a draft JSON file")
    p_audit.add_argument("file")
    p_audit.add_argument("--json", action="store_true")
    p_demo = sub.add_parser("demo", help="run the bundled demo draft")
    p_demo.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    try:
        data = DEMO if args.cmd == "demo" else json.load(open(args.file, encoding="utf-8"))
        result = audit(draft_from_dict(data))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result.to_dict(), indent=2, ensure_ascii=False)
          if args.json else render_markdown(result))
    return 0 if result.verdict == "publish" else 1


if __name__ == "__main__":
    raise SystemExit(main())
