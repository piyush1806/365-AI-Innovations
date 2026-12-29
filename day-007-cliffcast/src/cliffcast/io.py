"""Parsers: SRT / JSON transcripts, retention CSV exports, history bundles."""
from __future__ import annotations
import csv, io as _io, json, re
from .models import Segment, RetentionPoint, VideoHistory

_SRT_TIME = re.compile(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)")

def parse_srt(text: str) -> list[Segment]:
    segs, cur = [], None
    for line in text.splitlines():
        m = _SRT_TIME.search(line)
        if m:
            g = [int(x) for x in m.groups()]
            cur = Segment(g[0]*3600+g[1]*60+g[2]+g[3]/1000,
                          g[4]*3600+g[5]*60+g[6]+g[7]/1000, "")
            segs.append(cur)
        elif cur is not None and line.strip() and not line.strip().isdigit():
            cur.text = (cur.text + " " + line.strip()).strip()
    if not segs:
        raise ValueError("no SRT cues found")
    return segs

def parse_segments_json(text: str) -> list[Segment]:
    data = json.loads(text)
    rows = data["segments"] if isinstance(data, dict) else data
    return [Segment(float(r["start"]), float(r["end"]), str(r["text"]),
                    int(r.get("cuts", 0)), r.get("energy_db")) for r in rows]

def _time(v: str) -> float:
    v = v.strip()
    if ":" in v:
        parts = [float(p) for p in v.split(":")]
        t = 0.0
        for p in parts:
            t = t * 60 + p
        return t
    return float(v.rstrip("s%"))

def parse_retention_csv(text: str, duration: float | None = None) -> list[RetentionPoint]:
    """Accept YouTube Studio / TikTok / generic exports.

    Time column: seconds, mm:ss, or a 0-1 / 0-100 position (needs duration).
    Retention column: percent (0-100+) or fraction (0-1).
    """
    rows = [r for r in csv.reader(_io.StringIO(text)) if any(c.strip() for c in r)]
    if len(rows) < 3:
        raise ValueError("retention CSV needs a header and >=2 data rows")
    header = [c.strip().lower() for c in rows[0]]
    def find(keys, default):
        for i, h in enumerate(header):
            if any(k in h for k in keys):
                return i
        return default
    ti = find(["time", "position", "second", "elapsed"], 0)
    ri = find(["retention", "percent", "audience", "watch", "view"], 1 if ti == 0 else 0)
    pts = []
    for r in rows[1:]:
        try:
            t, v = _time(r[ti]), float(r[ri].strip().rstrip("%"))
        except (ValueError, IndexError):
            continue
        pts.append([t, v])
    if len(pts) < 2:
        raise ValueError("could not parse retention rows; check column headers")
    # position-as-fraction / percent-of-duration exports
    if duration and pts[-1][0] <= 1.01 and max(p[0] for p in pts) <= 1.01:
        for p in pts: p[0] *= duration
    elif duration and pts[-1][0] <= 100.5 and "position" in header[ti] and "%" in header[ti]:
        for p in pts: p[0] = p[0] / 100.0 * duration
    if max(p[1] for p in pts) <= 1.5:  # fraction -> percent
        for p in pts: p[1] *= 100.0
    pts.sort()
    return [RetentionPoint(t, v) for t, v in pts]

def load_history_bundle(text: str) -> list[VideoHistory]:
    """JSON: [{"video_id", "segments":[...], "retention_csv": "..."} |
              {"video_id", "segments":[...], "retention":[[t,pct],...]}]"""
    data = json.loads(text)
    out = []
    for v in data:
        segs = [Segment(float(s["start"]), float(s["end"]), str(s["text"]),
                        int(s.get("cuts", 0)), s.get("energy_db"))
                for s in v["segments"]]
        dur = v.get("duration") or (segs[-1].end if segs else None)
        if "retention_csv" in v:
            ret = parse_retention_csv(v["retention_csv"], dur)
        else:
            ret = [RetentionPoint(float(t), float(p)) for t, p in v["retention"]]
        out.append(VideoHistory(str(v.get("video_id", f"video-{len(out)}")),
                                segs, ret, dur))
    if not out:
        raise ValueError("history bundle is empty")
    return out
