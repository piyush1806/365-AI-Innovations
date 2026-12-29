"""Per-segment features. English + Hindi/Hinglish aware, fully deterministic."""
from __future__ import annotations
import re
from .models import Segment

FEATURES = ["wpm_dev", "silence_ratio", "filler_rate", "repetition",
            "no_question", "no_number", "cta", "sponsor", "hook_cue",
            "hinglish_ratio", "chars_per_sec", "position", "duration",
            "cuts_per_min", "energy_drop", "long_sentence"]

FILLER = {"um", "uh", "erm", "like", "basically", "actually", "matlab",
          "toh", "yaar", "arre", "woh", "yeh", "na", "hmm"}
CTA = {"subscribe", "follow", "like", "comment", "share", "bell",
       "channel", "video", "dekho", "karo", "batao"}
SPONSOR = {"sponsor", "sponsored", "discount", "offer", "coupon", "link",
           "description", "brand", "product", "price", "rupees", "₹"}
HOOK = {"secret", "galti", "mistake", "never", "nobody", "stop", "wait",
        "ruko", "kyun", "why", "how", "kaise", "truth", "sach", "free",
        "result", "warning", "dhyaan"}
HINGLISH = {"hai", "nahi", "kya", "mera", "tum", "aap", "kar", "raha",
            "gaya", "bhi", "aur", "lekin", "phir", "abhi", "bahut",
            "galti", "matlab", "toh", "kyun", "kaise", "dekho", "sach"}
_WORD = re.compile(r"[a-zA-Z\u0900-\u097F']+")
_NUM = re.compile(r"\d")

def words(text: str) -> list[str]:
    return [w.lower() for w in _WORD.findall(text)]

def extract(segments: list[Segment], total: float | None = None) -> list[dict[str, float]]:
    total = total or (segments[-1].end if segments else 1.0)
    out, prev_words, prev_energy = [], set(), None
    for i, s in enumerate(segments):
        ws = words(s.text)
        n = max(1, len(ws))
        wpm = len(ws) / s.duration * 60.0
        gap = 0.0
        if i + 1 < len(segments):
            gap = max(0.0, segments[i + 1].start - s.end)
        energy_drop = 0.0
        if s.energy_db is not None and prev_energy is not None:
            energy_drop = max(0.0, prev_energy - s.energy_db) / 10.0
        if s.energy_db is not None:
            prev_energy = s.energy_db
        cur = set(ws)
        rep = len(cur & prev_words) / max(1, len(cur)) if prev_words else 0.0
        prev_words = cur
        out.append({
            # deviation from a brisk-but-clear 165 wpm, scaled; both
            # dragging and gabbling raise cliff risk in the priors
            "wpm_dev": abs(wpm - 165.0) / 100.0,
            "silence_ratio": min(1.0, gap / s.duration),
            "filler_rate": sum(w in FILLER for w in ws) / n,
            "repetition": rep,
            "no_question": 0.0 if "?" in s.text else 1.0,
            "no_number": 0.0 if _NUM.search(s.text) else 1.0,
            "cta": min(1.0, sum(w in CTA for w in ws) / 3.0),
            "sponsor": min(1.0, sum(w in SPONSOR for w in ws) / 3.0),
            "hook_cue": min(1.0, sum(w in HOOK for w in ws) / 2.0),
            "hinglish_ratio": sum(w in HINGLISH for w in ws) / n,
            "chars_per_sec": len(s.text) / s.duration / 20.0,
            "position": s.start / max(1.0, total),
            "duration": s.duration / 10.0,
            "cuts_per_min": s.cuts / s.duration * 60.0 / 10.0,
            "energy_drop": min(1.0, energy_drop),
            "long_sentence": min(1.0, n / 35.0),
        })
    return out

def vector(feat: dict[str, float]) -> list[float]:
    return [float(feat.get(k, 0.0)) for k in FEATURES]
