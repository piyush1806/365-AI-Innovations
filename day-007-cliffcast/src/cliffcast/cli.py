from __future__ import annotations
import argparse, json, logging, pathlib, sys
from .audit import audit, train, render_markdown
from .io import parse_srt, parse_segments_json, load_history_bundle
from .model import CliffModel
from .synth import make_history, demo_draft

def _segments(path: str):
    text = pathlib.Path(path).read_text(encoding="utf-8")
    return parse_srt(text) if path.lower().endswith(".srt") else parse_segments_json(text)

def main(argv=None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    p = argparse.ArgumentParser(prog="cliffcast",
        description="Learn your own retention cliffs; audit the next draft before you post.")
    sub = p.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("train", help="train on a history bundle JSON")
    t.add_argument("history"); t.add_argument("--out", default="cliffcast-model.json")
    a = sub.add_parser("audit", help="audit an SRT/JSON transcript")
    a.add_argument("transcript"); a.add_argument("--model")
    a.add_argument("--md", action="store_true", help="markdown instead of JSON")
    sub.add_parser("demo", help="synthetic history -> train -> audit a draft")
    args = p.parse_args(argv)
    try:
        if args.cmd == "train":
            model, metrics = train(load_history_bundle(
                pathlib.Path(args.history).read_text(encoding="utf-8")))
            pathlib.Path(args.out).write_text(model.to_json(), encoding="utf-8")
            print(json.dumps({"model": args.out, **metrics}, indent=2))
        elif args.cmd == "audit":
            model = (CliffModel.from_json(pathlib.Path(args.model).read_text())
                     if args.model else CliffModel())
            report = audit(_segments(args.transcript), model)
            print(render_markdown(report) if args.md else json.dumps(report, indent=2))
        else:
            model, metrics = train(make_history())
            print("SYNTHETIC demo (not a real channel):", json.dumps(metrics))
            print(render_markdown(audit(demo_draft(), model)))
    except (ValueError, FileNotFoundError, KeyError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
