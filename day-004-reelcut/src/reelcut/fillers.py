"""Filler / stutter detection for English, Hindi and Hinglish speech.

Conservative by default: only sounds that are (almost) never content —
um, uh, er, hmm, अं, हम्म — are cut. Words that *can* carry meaning
(like, basically, matlab, toh, actually) are cut only with
``aggressive=True``, because deleting a meaningful "like" ("I like it")
or "toh" changes the sentence. That safety split is deliberate: paid
tools cut aggressively and occasionally eat real words.
"""
from __future__ import annotations

import re

from .models import Word

# Never-content fillers (safe to cut always).
SAFE_FILLERS = {
    "um", "umm", "uh", "uhh", "er", "erm", "ah", "eh", "hmm", "mm", "mhm",
    "uh-huh", "huh",
    # Hindi (Devanagari) hesitation sounds
    "अं", "आं", "हम्म", "उं", "एं",
    # Hinglish romanised hesitations
    "hmm", "umm", "ahh",
}

# Sometimes-content fillers (cut only in aggressive mode).
AGGRESSIVE_FILLERS = {
    "like", "basically", "actually", "literally", "right", "so",
    # Hinglish discourse fillers — meaningful in many sentences
    "matlab", "toh", "bas", "acha", "accha", "theek", "hai-na", "na",
    "मतलब", "तो", "बस", "अच्छा", "ठीक",
}

# Multi-word filler phrases, matched before single words.
SAFE_PHRASES = [("you", "know"), ("i", "mean"), ("kind", "of"), ("sort", "of")]
AGGRESSIVE_PHRASES = [("you", "see"), ("at", "the", "end", "of", "the", "day")]

_PUNCT = re.compile(r"^[^\w\u0900-\u097F]+|[^\w\u0900-\u097F]+$")


def normalise(text: str) -> str:
    """Lowercase + strip edge punctuation, keeping Devanagari intact."""
    return _PUNCT.sub("", text.strip().lower())


def detect_fillers(words: list[Word], aggressive: bool = False,
                   remove_repeats: bool = True) -> tuple[list[Word], list[Word]]:
    """Split words into (kept, removed). Order and timestamps preserved."""
    singles = SAFE_FILLERS | (AGGRESSIVE_FILLERS if aggressive else set())
    phrases = SAFE_PHRASES + (AGGRESSIVE_PHRASES if aggressive else [])
    norms = [normalise(w.text) for w in words]
    removed_idx: set[int] = set()

    # Phrases first so "you know" is one cut, not two half-cuts.
    for phrase in phrases:
        n = len(phrase)
        for i in range(len(words) - n + 1):
            if tuple(norms[i:i + n]) == phrase and not any(
                    j in removed_idx for j in range(i, i + n)):
                removed_idx.update(range(i, i + n))

    for i, norm in enumerate(norms):
        if i not in removed_idx and norm in singles:
            removed_idx.add(i)

    if remove_repeats:
        # Stutter: same word twice back-to-back with a short gap -> drop first.
        # ("very very good" emphasis has a deliberate cadence; gap guard helps,
        # but this stays a heuristic — see README limits.)
        for i in range(1, len(words)):
            if (norms[i] and norms[i] == norms[i - 1]
                    and (i - 1) not in removed_idx and i not in removed_idx
                    and words[i].start - words[i - 1].end <= 0.35):
                removed_idx.add(i - 1)

    kept = [w for i, w in enumerate(words) if i not in removed_idx]
    removed = [w for i, w in enumerate(words) if i in removed_idx]
    return kept, removed


def script_of(text: str) -> str:
    """'devanagari' | 'latin' | 'mixed' | 'other' — drives caption casing."""
    dev = any("\u0900" <= c <= "\u097f" for c in text)
    lat = any(c.isascii() and c.isalpha() for c in text)
    if dev and lat:
        return "mixed"
    if dev:
        return "devanagari"
    if lat:
        return "latin"
    return "other"
