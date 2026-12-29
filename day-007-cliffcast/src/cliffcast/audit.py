"""Align retention curves to segments, label cliffs, audit a new draft.

A segment is labelled a cliff when the retention drop across it is in
the creator's own worst quartile (relative, not a platform benchmark)
and at least 1.5 percentage points — so the model learns what *this*
audience punishes, which for one channel is sponsor reads and for
another is slow Hindi setup lines.
"""
from __future__ import annotations
import copy, statistics
from .features import extract, vector, FEATURES
from .model import CliffModel, auc, brier
from .models import Segment, VideoHistory, RiskSegment, Fix

def retention_at(history: VideoHistory, t: float) -> float:
    pts = history.retention
    if t <= pts[0].t: return pts[0].pct
    if t >= pts[-1].t: return pts[-1].pct
    for a, b in zip(pts, pts[1:]):
        if a.t <= t <= b.t:
            f = (t - a.t) / max(1e-9, b.t - a.t)
            return a.pct + f * (b.pct - a.pct)
    return pts[-1].pct

def labelled(history: list[VideoHistory]):
    """Return (X, y, groups) with per-video relative cliff labels."""
    X, y, groups = [], [], []
    for v in history:
        feats = extract(v.segments, v.total())
        drops = [retention_at(v, s.start) - retention_at(v, s.end)
                 for s in v.segments]
        if len(drops) >= 4:
            q3 = statistics.quantiles(drops, n=4)[2]
        else:
            q3 = max(drops) if drops else 0.0
        threshold = max(1.5, q3)
        for f, d in zip(feats, drops):
            X.append(vector(f)); y.append(1 if d >= threshold else 0)
            groups.append(v.video_id)
    return X, y, groups

def train(history: list[VideoHistory]) -> tuple[CliffModel, dict]:
    X, y, groups = labelled(history)
    model = CliffModel().fit(X, y, n_videos=len(history))
    # leave-one-video-out: the honest estimate for a *new* video
    scores, truth = [], []
    for vid in sorted(set(groups)):
        tr = [i for i, g in enumerate(groups) if g != vid]
        te = [i for i, g in enumerate(groups) if g == vid]
        if len(set(y[i] for i in tr)) < 2 or len(tr) < 20:
            continue
        m = CliffModel().fit([X[i] for i in tr], [y[i] for i in tr])
        scores += [m.predict(X[i]) for i in te]
        truth += [y[i] for i in te]
    metrics = {"segments": len(X), "cliffs": sum(y), "videos": len(history),
               "lovo_auc": round(auc(scores, truth), 3) if scores else None,
               "lovo_brier": round(brier(scores, truth), 3) if scores else None,
               "lovo_n": len(scores)}
    return model, metrics

_FIXES = [
    ("Cut the dead air after this line (gap -> 0.15s)", "silence"),
    ("Remove filler words from this line", "filler"),
    ("Add a visual cut / punch-in inside this segment", "cut"),
    ("Open with a question or a concrete number", "hook"),
    ("Split this long line into two shorter beats", "split"),
    ("Move the CTA/sponsor ask after the payoff", "cta"),
]

def _counterfactual(segments, idx, kind, model, total):
    segs = copy.deepcopy(segments)
    s = segs[idx]
    if kind == "silence" and idx + 1 < len(segs):
        shift = max(0.0, segs[idx + 1].start - s.end - 0.15)
        for later in segs[idx + 1:]:
            later.start -= shift; later.end -= shift
    elif kind == "filler":
        from .features import FILLER, words
        s.text = " ".join(w for w in s.text.split()
                          if w.lower().strip(",.") not in FILLER) or s.text
    elif kind == "cut":
        s.cuts += 2
    elif kind == "hook":
        s.text = "Kyun? " + s.text.rstrip(".") + " — 3 cheezein."
    elif kind == "split":
        mid = (s.start + s.end) / 2
        half = s.text.split()
        segs[idx:idx+1] = [Segment(s.start, mid, " ".join(half[:len(half)//2])),
                           Segment(mid, s.end, " ".join(half[len(half)//2:]),
                                   s.cuts, s.energy_db)]
    elif kind == "cta":
        from .features import CTA, SPONSOR
        s.text = " ".join(w for w in s.text.split()
                          if w.lower().strip(",.!") not in CTA | SPONSOR) or s.text
    feats = extract(segs, total)
    return model.predict(vector(feats[idx]))

def audit(segments: list[Segment], model: CliffModel | None = None,
          top_fixes: int = 3) -> dict:
    model = model or CliffModel()
    total = segments[-1].end if segments else 0.0
    feats = extract(segments, total)
    risks: list[RiskSegment] = []
    for i, (s, f) in enumerate(zip(segments, feats)):
        x = vector(f)
        risk = model.predict(x)
        drivers = [(k, v) for k, v in model.contributions(x) if v > 0.05][:3]
        fixes = []
        for action, kind in _FIXES:
            after = _counterfactual(segments, i, kind, model, total)
            if risk - after > 0.02:
                fixes.append(Fix(action, risk, after))
        fixes.sort(key=lambda fx: -fx.delta)
        risks.append(RiskSegment(i, s.start, s.end, s.text, risk,
                                 drivers, fixes[:top_fixes]))
    ranked = sorted(risks, key=lambda r: -r.risk)
    return {
        "calibrated": model.calibrated,
        "trained_on": {"segments": model.n_train, "videos": model.n_videos},
        "mean_risk": round(sum(r.risk for r in risks) / max(1, len(risks)), 4),
        "segments": [r.to_dict() for r in risks],
        "top_risks": [r.to_dict() for r in ranked[:5]],
        "weights": {k: round(w, 3) for k, w in zip(FEATURES, model.weights)},
        "note": ("Risk = P(segment is in your own worst-quartile retention "
                 "drop). Calibrated on your history." if model.calibrated else
                 "UNCALIBRATED cold-start priors (generic rules of thumb). "
                 "Train on your retention exports before trusting ranks."),
    }

def render_markdown(report: dict) -> str:
    lines = ["# CliffCast audit", "",
             f"Calibrated: **{report['calibrated']}** · mean cliff risk "
             f"**{report['mean_risk']:.2f}**", "", f"_{report['note']}_", "",
             "## Riskiest segments"]
    for r in report["top_risks"]:
        lines.append(f"\n### {r['start']:.1f}–{r['end']:.1f}s · risk {r['risk']:.2f}")
        lines.append(f"> {r['text']}")
        if r["drivers"]:
            lines.append("Drivers: " + ", ".join(
                f"{k} (+{v:.2f})" for k, v in r["drivers"]))
        for f in r["fixes"]:
            lines.append(f"- Fix: {f['action']} "
                         f"(risk {f['risk_before']:.2f} -> {f['risk_after']:.2f})")
    return "\n".join(lines) + "\n"
