"""CLI: querygate check --sql "..." --schema schema.json [--policy policy.json]

Exit codes: 0 allow / allow_with_warnings, 2 blocked, 1 usage error.
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from .explain import explain
from .guard import QueryGate


def _load_json(path: str | None) -> dict | None:
    return json.loads(Path(path).read_text()) if path else None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="querygate",
                                     description="Pre-execution guardrail for agent SQL")
    sub = parser.add_subparsers(dest="cmd", required=True)
    check = sub.add_parser("check", help="check one SQL statement")
    check.add_argument("--sql", help="SQL text (or use --sql-file / stdin)")
    check.add_argument("--sql-file")
    check.add_argument("--schema", help="schema JSON with tables/rows/columns/relationships")
    check.add_argument("--policy", help="policy JSON")
    check.add_argument("--json", action="store_true", help="machine-readable output")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s %(message)s")

    sql = args.sql or (Path(args.sql_file).read_text() if args.sql_file
                       else sys.stdin.read())
    if not sql.strip():
        parser.error("no SQL provided")
    gate = QueryGate(schema=_load_json(args.schema), policy=_load_json(args.policy))
    verdict = gate.check(sql)
    if args.json:
        out = verdict.to_dict()
        out["explanation"] = explain(verdict, sql)
        print(json.dumps(out, indent=2))
    else:
        print(explain(verdict, sql))
    return 2 if verdict.blocked else 0


if __name__ == "__main__":
    raise SystemExit(main())
