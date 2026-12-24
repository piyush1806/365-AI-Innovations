"""CLI: `citegate demo` and `citegate verify --input sample.json`.

Exit codes for CI gating: 0 = pass, 2 = warn, 3 = block, 1 = usage/IO error.
Input JSON: {"answer": "...", "chunks": [{"id": "c1", "text": "..."}]}
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from .models import Chunk, GateVerdict, Policy
from .verifier import CiteGate

DEMO_ANSWER = (
    "Revenue grew 12% in 2025 [c1]. "
    "The company opened 40 new stores in India [c2]. "
    "Profit margins doubled to 30% last year [c1]. "
    "The CEO announced a merger with Acme Corp yesterday."
)
DEMO_CHUNKS = [
    Chunk("c1", "Revenue grew 12% in 2025, driven by subscription sales. "
                "Profit margins improved slightly to 14%.", source="annual-report"),
    Chunk("c2", "The company opened 40 new stores in India during 2025.",
          source="press-release"),
]

_EXIT = {GateVerdict.PASS: 0, GateVerdict.WARN: 2, GateVerdict.BLOCK: 3}


def _print_report(report, show_repair: bool = True) -> None:
    print(f"VERDICT: {report.verdict.value.upper()}  "
          f"supported_ratio={report.supported_ratio:.2f}  counts={report.counts}")
    for claim in report.claims:
        print(f"  [{claim.status.value:18}] {claim.sentence}")
        for reason in claim.reasons:
            print(f"      - {reason}")
    if show_repair:
        print(f"\nRepaired answer:\n  {report.repaired_answer or '(empty)'}")


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(prog="citegate")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("demo", help="run the built-in offline demo")
    verify = sub.add_parser("verify", help="verify an answer from a JSON file")
    verify.add_argument("--input", required=True)
    verify.add_argument("--repair-mode", default="strip",
                        choices=["strip", "annotate", "none"])
    verify.add_argument("--json", action="store_true", help="emit JSON report")
    args = parser.parse_args(argv)

    try:
        if args.cmd == "demo":
            report = CiteGate().verify(DEMO_ANSWER, DEMO_CHUNKS)
            _print_report(report)
            return _EXIT[report.verdict]
        data = json.loads(Path(args.input).read_text(encoding="utf-8"))
        chunks = [Chunk(c["id"], c["text"], c.get("source", ""))
                  for c in data["chunks"]]
        report = CiteGate(policy=Policy(repair_mode=args.repair_mode)).verify(
            data["answer"], chunks)
        if args.json:
            print(json.dumps(report.to_dict(), indent=2))
        else:
            _print_report(report)
        return _EXIT[report.verdict]
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
