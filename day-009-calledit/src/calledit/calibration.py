from __future__ import annotations
import logging, math, re
from collections import Counter

log = logging.getLogger("calledit.calibration")
EPS = 1e-9

def brier(pairs: list[tuple[float, int]]) -> float | None:
    return sum((p - y) ** 2 for p, y in pairs) / len(pairs) if pairs else None

def log_loss(pairs: list[tuple[float, int]]) -> float | None:
    if not pairs: return None
    return -sum(y * math.log(max(p, EPS)) + (1 - y) * math.log(max(1 - p, EPS))
                for p, y in pairs) / len(pairs)

def auc(pairs: list[tuple[float, int]]) -> float | None:
    """Rank AUC with tie handling (Mann-Whitney)."""
    pos = [p for p, y in pairs if y == 1]; neg = [p for p, y in pairs if y == 0]
    if not pos or not neg: return None
    wins = sum(1.0 if a > b else 0.5 if a == b else 0.0 for a in pos for b in neg)
    return wins / (len(pos) * len(neg))

def calibration_bins(pairs, n_bins: int = 5) -> list[dict]:
    bins = []
    for i in range(n_bins):
        lo, hi = i / n_bins, (i + 1) / n_bins
        sel = [(p, y) for p, y in pairs if lo <= p < hi or (i == n_bins - 1 and p == 1.0)]
        if sel:
            bins.append({"range": [round(lo, 2), round(hi, 2)], "n": len(sel),
                         "mean_predicted": round(sum(p for p, _ in sel) / len(sel), 3),
                         "observed_rate": round(sum(y for _, y in sel) / len(sel), 3)})
    return bins

def ece(pairs, n_bins: int = 5) -> float | None:
    if not pairs: return None
    return sum(b["n"] / len(pairs) * abs(b["mean_predicted"] - b["observed_rate"])
               for b in calibration_bins(pairs, n_bins))

def _ranks(xs: list[float]) -> list[float]:
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    ranks = [0.0] * len(xs); i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]: j += 1
        avg = (i + j) / 2 + 1
        for k in range(i, j + 1): ranks[order[k]] = avg
        i = j + 1
    return ranks

def spearman(xs: list[float], ys: list[float]) -> float | None:
    if len(xs) < 3 or len(set(xs)) < 2 or len(set(ys)) < 2: return None
    rx, ry = _ranks(xs), _ranks(ys)
    mx, my = sum(rx) / len(rx), sum(ry) / len(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = math.sqrt(sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry))
    return num / den if den else None

def feature_trust(rows: list[dict]) -> list[dict]:
    """Which pre-publish signals actually track log-views on THIS channel?

    Spearman per feature, shrunk toward 0 for small n (trust = rho * n/(n+8))
    so 4 lucky posts cannot crown a signal.
    """
    names = sorted({k for r in rows for k in r["prediction"].features})
    out = []
    for name in names:
        xs, ys = [], []
        for r in rows:
            if name in r["prediction"].features:
                xs.append(float(r["prediction"].features[name]))
                ys.append(math.log1p(r["outcome"].views))
        rho = spearman(xs, ys)
        if rho is None: continue
        trust = rho * len(xs) / (len(xs) + 8)
        out.append({"feature": name, "n": len(xs), "spearman_rho": round(rho, 3),
                    "trust": round(trust, 3),
                    "verdict": ("trust" if trust >= 0.25 else
                                "weak" if trust >= 0.1 else
                                "inverted signal (lower is better)" if trust <= -0.25 else
                                "ignore" if trust <= -0.1 else "unproven")})
    return sorted(out, key=lambda d: -abs(d["trust"]))

def calibration_report(rows: list[dict]) -> dict:
    labelled = [r for r in rows if r["outperformed"] is not None]
    pairs = [(r["prediction"].p_outperform, int(r["outperformed"])) for r in labelled]
    base_rate = (sum(y for _, y in pairs) / len(pairs)) if pairs else None
    # skill vs always predicting the base rate
    b, b_base = brier(pairs), (brier([(base_rate, y) for _, y in pairs]) if pairs else None)
    report = {
        "n_scored": len(pairs), "n_unlabelled": len(rows) - len(labelled),
        "base_rate": round(base_rate, 3) if base_rate is not None else None,
        "brier": round(b, 4) if b is not None else None,
        "brier_base_rate": round(b_base, 4) if b_base is not None else None,
        "brier_skill": round(1 - b / b_base, 3) if b and b_base else None,
        "log_loss": round(log_loss(pairs), 4) if pairs else None,
        "auc": round(auc(pairs), 3) if auc(pairs) is not None else None,
        "ece": round(ece(pairs), 3) if pairs else None,
        "bins": calibration_bins(pairs),
        "feature_trust": feature_trust(rows),
        "warnings": [],
    }
    if len(pairs) < 10:
        report["warnings"].append(
            f"only {len(pairs)} scored calls — calibration is indicative, not conclusive; "
            "keep logging (aim 20+)")
    if report["brier_skill"] is not None and report["brier_skill"] <= 0:
        report["warnings"].append(
            "your calls are no better than always guessing the base rate — "
            "the signals you log are not predicting on this channel yet")
    return report

# -- hook similarity (offline TF-IDF; no embeddings key needed) ----------
_TOKEN = re.compile(r"[a-z0-9\u0900-\u097F]+")
def _tokens(text: str) -> list[str]:
    return _TOKEN.findall(text.lower())

def hook_similarity_score(new_hook: str, rows: list[dict]) -> dict:
    """Cosine TF-IDF of a draft hook vs past winners/losers (log-views weighted)."""
    docs = [(r["prediction"].hook, math.log1p(r["outcome"].views)) for r in rows
            if r["prediction"].hook]
    if not docs or not new_hook.strip():
        return {"score": None, "reason": "no past hooks logged yet"}
    df = Counter(t for hook, _ in docs for t in set(_tokens(hook)))
    n = len(docs)
    def vec(text):
        tf = Counter(_tokens(text))
        return {t: c * (math.log((n + 1) / (df.get(t, 0) + 1)) + 1) for t, c in tf.items()}
    def cos(a, b):
        num = sum(v * b.get(t, 0) for t, v in a.items())
        den = math.sqrt(sum(v*v for v in a.values())) * math.sqrt(sum(v*v for v in b.values()))
        return num / den if den else 0.0
    nv, sims = vec(new_hook), []
    for hook, logv in docs:
        sims.append((cos(nv, vec(hook)), logv, hook))
    sims.sort(reverse=True)
    wsum = sum(s for s, _, _ in sims)
    weighted = (sum(s * lv for s, lv, _ in sims) / wsum) if wsum > 0 else None
    return {"score": round(weighted, 3) if weighted is not None else None,
            "interpretation": "similarity-weighted log-views of past hooks; "
                              "compare across draft hooks, not an absolute forecast",
            "nearest": [{"hook": h, "similarity": round(s, 3),
                         "views": round(math.expm1(lv))} for s, lv, h in sims[:3]]}
