"""Profanity (English + Hinglish, incl. obfuscation) and personal-data leaks.

Returns timestamped bleep ranges so the creator can mute exactly those
words in the edit instead of re-recording. Word list is deliberately small
and configurable; severity reflects advertiser-friendliness, not morality.
"""
from __future__ import annotations

import re

from .models import Draft, Finding, Severity

STRONG = {"fuck", "fucking", "bitch", "bastard", "chutiya", "madarchod",
          "behenchod", "bhosdike", "randi", "harami"}
MILD = {"shit", "damn", "hell", "saala", "kamina", "ullu", "bakwaas"}

PHONE = re.compile(r"(?<![\d+])(?:\+91[\s-]?)?[6-9]\d{9}(?!\d)")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
UPI = re.compile(r"\b[\w.-]{2,}@(okhdfcbank|okicici|oksbi|okaxis|paytm|ybl|upi)\b", re.I)


def _normalise(token: str) -> str:
    # f*ck / f.u.c.k / fuuuck -> fuck ; saaaala -> saala handled by squeeze
    t = re.sub(r"[^a-z]", "", token.lower())
    t = re.sub(r"(.)\1{2,}", r"\1\1", t)
    return t


def _is_strong(token: str) -> bool:
    t = _normalise(token)
    if t in STRONG:
        return True
    # masked forms: f*ck, ch*t*ya -> consonant skeleton match
    if "*" in token or "." in token:
        skel = re.sub(r"[^a-z]", "", token.lower())
        return any(len(s) >= len(skel) and s.startswith(skel[:1])
                   and s.endswith(skel[-1:]) and len(s) - len(skel) <= 2
                   for s in STRONG)
    return False


def check_language(draft: Draft) -> tuple[list[Finding], list[dict]]:
    findings: list[Finding] = []
    bleeps: list[dict] = []

    def scan(text: str, start: float | None, end: float | None):
        for tok in re.findall(r"[A-Za-z][A-Za-z.*]*", text):
            strong, mild = _is_strong(tok), _normalise(tok) in MILD
            if not (strong or mild):
                continue
            sev = Severity.WARNING if strong else Severity.INFO
            findings.append(Finding(
                "LANG-PROFANITY", sev,
                f"{'Strong' if strong else 'Mild'} profanity: '{tok}'",
                evidence=tok,
                fix="Bleep/cut this word for brand-safe distribution, or keep "
                    "knowing some advertisers and platforms limit reach.",
                start=start, end=end))
            if start is not None and end is not None:
                bleeps.append({"start": start, "end": end, "word": tok})

    if draft.caption:
        scan(draft.caption, None, None)
    for seg in draft.segments:
        scan(seg.text, seg.start, seg.end)

    # Personal data spoken/shown in the draft (own or someone else's).
    for label, rx in (("phone number", PHONE), ("email address", EMAIL),
                      ("UPI id", UPI)):
        for text, start, end in [(draft.caption, None, None)] + \
                [(s.text, s.start, s.end) for s in draft.segments]:
            m = rx.search(text or "")
            if m:
                findings.append(Finding(
                    "PRIV-PERSONAL-DATA", Severity.BLOCKER,
                    f"Personal data in draft: {label}",
                    evidence=m.group(0)[:4] + "•••",  # never echo it back in full
                    fix=f"Remove/blur the {label} before publishing; doxxing "
                        f"and spam risk even if it is your own.",
                    start=start, end=end))
                break
    return findings, _merge(bleeps)


def _merge(ranges: list[dict]) -> list[dict]:
    if not ranges:
        return []
    ranges = sorted(ranges, key=lambda r: r["start"])
    merged = [dict(ranges[0])]
    for r in ranges[1:]:
        last = merged[-1]
        if r["start"] <= last["end"] + 0.05:
            last["end"] = max(last["end"], r["end"])
            last["word"] += f", {r['word']}"
        else:
            merged.append(dict(r))
    return merged
