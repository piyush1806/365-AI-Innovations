"""Transcript -> thumbnail hook text.

A thumbnail should complement the title, not repeat it. Hooks are mined
from what was actually said (numbers, questions, negations, stakes),
shortened to <=4 words where possible, and penalised for title overlap.
Hindi/Hinglish cues are first-class: creators mixing languages lose
exactly these words in English-only generators.
"""
from __future__ import annotations
import re
from .models import Hook

STOP = set("the a an and or of to in is it this that with for on you your i we by from at as are was be "
           "hai hain ka ki ke mein se aur bhi toh na ne ko par ye woh kya".split())
CURIOSITY = {"secret", "never", "nobody", "mistake", "wrong", "stop", "why",
             "how", "truth", "hidden", "free", "first", "last", "before",
             "galti", "raaz", "kabhi", "mat", "kyun", "sach", "chhupa",
             "pehle", "bina", "asli", "jhooth", "dhokha"}
STAKES = {"money", "rupees", "lakh", "crore", "job", "salary", "views",
          "paisa", "naukri", "kamai", "nuksan", "bachao", "₹", "rs"}
NEGATION = {"not", "no", "never", "don't", "dont", "nahi", "nahin", "mat", "band"}


def _words(s: str) -> list[str]:
    return re.findall(r"[A-Za-zÀ-ÿऀ-ॿ₹][A-Za-zÀ-ÿऀ-ॿ0-9₹%']*|\d+(?:\.\d+)?%?", s)


def title_overlap(hook: str, title: str) -> float:
    h = [w.lower() for w in _words(hook) if w.lower() not in STOP]
    if not h:
        return 0.0
    t = {w.lower() for w in _words(title)}
    return sum(1 for w in h if w in t) / len(h)


def _score_phrase(words: list[str], title: str) -> tuple[float, list[str]]:
    low = [w.lower() for w in words]
    score, reasons = 0.0, []
    if any(any(c.isdigit() for c in w) for w in words):
        score += 3.0; reasons.append("number")
    if set(low) & CURIOSITY:
        score += 2.0; reasons.append("curiosity")
    if set(low) & STAKES:
        score += 1.5; reasons.append("stakes")
    if set(low) & NEGATION:
        score += 1.0; reasons.append("negation")
    if 2 <= len(words) <= 4:
        score += 1.0; reasons.append("short")
    elif len(words) > 5:
        score -= 1.5; reasons.append("too-long")
    score -= 0.4 * sum(1 for w in low if w in STOP)
    ov = title_overlap(" ".join(words), title)
    if ov > 0:
        score -= 3.0 * ov; reasons.append(f"title-overlap {ov:.0%}")
    return score, reasons


def extract_hooks(transcript: str, title: str = "", limit: int = 8) -> list[Hook]:
    """Mine hook candidates from sentences and sliding 2-4 word windows."""
    sentences = [s.strip() for s in re.split(r"[.!?\n]+", transcript) if s.strip()]
    seen: dict[str, Hook] = {}
    for sent in sentences:
        words = _words(sent)
        is_q = "?" in sent
        for n in (4, 3, 2):
            for i in range(max(0, len(words) - n + 1)):
                window = words[i:i + n]
                while window and window[0].lower() in STOP:
                    window = window[1:]
                while window and window[-1].lower() in STOP:
                    window = window[:-1]
                if len(window) < 2 or all(w.lower() in STOP for w in window):
                    continue
                window = [f"{int(w):,}" if w.isdigit() and int(w) >= 1000 else w
                          for w in window]
                text = " ".join(window).upper()
                score, reasons = _score_phrase(window, title)
                if is_q:
                    score += 0.5; reasons.append("question")
                if score <= 0:
                    continue
                prev = seen.get(text)
                if prev is None or score > prev.score:
                    seen[text] = Hook(text=text, score=round(score, 2),
                                      reasons=reasons, source=sent[:120])
    ranked = sorted(seen.values(), key=lambda h: -h.score)
    # diversity: one hook per source sentence first, then fill; also drop
    # near-duplicates so A/B variants test different angles, not word order
    out: list[Hook] = []
    for h in ranked + ranked:
        if h in out:
            continue
        if len(out) < limit and any(o.source == h.source for o in out) \
                and any(x.source not in {o.source for o in out} for x in ranked):
            continue
        hw = set(h.text.split())
        def jaccard(a, b):
            return len(a & b) / max(1, len(a | b))
        if any(jaccard(hw, set(o.text.split())) > 0.34 for o in out):
            continue
        out.append(h)
        if len(out) >= limit:
            break
    return out


def fallback_hooks(title: str) -> list[Hook]:
    """When no transcript exists, derive honest generic variants from title."""
    words = [w for w in _words(title) if w.lower() not in STOP][:4]
    base = " ".join(words).upper() or "WATCH THIS"
    return [Hook(base, 1.0, ["from-title"], title),
            Hook("WATCH TILL END", 0.5, ["generic"], ""),
            Hook("YE GALTI MAT KARNA", 0.5, ["generic-hinglish"], "")]
