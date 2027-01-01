"""Load comment exports: JSON list, YouTube API shape, JSONL, or CSV."""
from __future__ import annotations
import csv, io, json
from pathlib import Path
from .models import Comment

def load_comments(path: str | Path) -> list[Comment]:
    p = Path(path); raw = p.read_text(encoding="utf-8")
    if p.suffix.lower() == ".csv":
        return [Comment.from_dict(r) for r in csv.DictReader(io.StringIO(raw))]
    if p.suffix.lower() in (".jsonl", ".ndjson"):
        return [Comment.from_dict(json.loads(line)) for line in raw.splitlines() if line.strip()]
    data = json.loads(raw)
    rows = data.get("items") or data.get("comments") or data if isinstance(data, dict) else data
    if not isinstance(rows, list):
        raise ValueError("expected a JSON list, or an object with 'items'/'comments'")
    return [Comment.from_dict(r) for r in rows]

def load_catalog(path: str | Path | None) -> list[dict]:
    if not path:
        return []
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    rows = data.get("videos") or data if isinstance(data, dict) else data
    return [{"title": str(r.get("title", "")), "transcript": str(r.get("transcript", ""))} for r in rows]
