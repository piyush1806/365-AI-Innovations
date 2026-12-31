from __future__ import annotations
import argparse, json, logging, os, sys
from .ledger import Ledger, LedgerError
from .models import Prediction, Outcome
from .calibration import calibration_report, hook_similarity_score

def _features(s: str | None) -> dict[str, float]:
    out = {}
    for part in (s or "").split(","):
        if "=" in part:
            k, v = part.split("=", 1); out[k.strip()] = float(v)
    return out

def main(argv=None) -> int:
    logging.basicConfig(level=os.getenv("CALLEDIT_LOG_LEVEL", "WARNING"))
    ap = argparse.ArgumentParser(prog="calledit",
        description="Seal a pre-publish call, score it against reality.")
    ap.add_argument("--db", default=os.getenv("CALLEDIT_DB", "calledit.db"))
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("call", help="register a sealed prediction BEFORE publishing")
    p.add_argument("video_id"); p.add_argument("title")
    p.add_argument("--platform", default="instagram"); p.add_argument("--hook", default="")
    p.add_argument("--variant", default=""); p.add_argument("--p", type=float, default=0.5,
                   help="probability this beats your rolling median")
    p.add_argument("--predicted-views", type=float)
    p.add_argument("--features", help="hook_score=82,cliff_risk=0.3,thumb_score=71")

    p = sub.add_parser("outcome", help="record actuals after the horizon")
    p.add_argument("video_id"); p.add_argument("views", type=float)
    p.add_argument("--likes", type=float, default=0); p.add_argument("--shares", type=float, default=0)
    p.add_argument("--retention", type=float); p.add_argument("--horizon-hours", type=float, default=168)

    p = sub.add_parser("import", help="import outcomes CSV from a platform export")
    p.add_argument("csv"); p.add_argument("--horizon-hours", type=float, default=168)

    sub.add_parser("report", help="calibration + which signals to trust")
    p = sub.add_parser("hook", help="score a draft hook vs past winners")
    p.add_argument("text")
    p = sub.add_parser("export"); p.add_argument("csv")
    sub.add_parser("demo", help="run the labelled synthetic demo end-to-end")

    a = ap.parse_args(argv)
    led = Ledger(":memory:" if a.cmd == "demo" else a.db)
    try:
        if a.cmd == "call":
            pred = led.register(Prediction(
                video_id=a.video_id, title=a.title, platform=a.platform, hook=a.hook,
                variant=a.variant, p_outperform=a.p, predicted_views=a.predicted_views,
                features=_features(a.features)))
            print(json.dumps({"registered": pred.video_id, "seal": pred.seal}, indent=2))
        elif a.cmd == "outcome":
            led.record_outcome(Outcome(video_id=a.video_id, views=a.views, likes=a.likes,
                shares=a.shares, avg_retention_pct=a.retention, horizon_hours=a.horizon_hours))
            print(f"outcome recorded for {a.video_id}")
        elif a.cmd == "import":
            print(f"imported {led.import_outcomes_csv(a.csv, a.horizon_hours)} outcomes")
        elif a.cmd == "report":
            print(json.dumps(calibration_report(led.joined()), indent=2))
        elif a.cmd == "hook":
            print(json.dumps(hook_similarity_score(a.text, led.joined()), indent=2))
        elif a.cmd == "export":
            print(f"exported {led.export_csv(a.csv)} rows to {a.csv}")
        elif a.cmd == "demo":
            from .demo import run_demo
            print(json.dumps(run_demo(led), indent=2))
    except LedgerError as e:
        print(f"error: {e}", file=sys.stderr); return 1
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
