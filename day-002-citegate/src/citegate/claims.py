"""Sentence splitting, citation extraction and factual-claim detection."""
from __future__ import annotations

import re

_CITATION_RE = re.compile(r"\[(?:cite:)?([A-Za-z0-9][A-Za-z0-9_\-:.]*)\]")
# Split after terminal punctuation, but not inside decimals like 3.14.
_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(\[])")

_NON_CLAIM_PREFIXES = (
    "i don't know", "i do not know", "sorry", "hello", "hi ", "thanks",
    "thank you", "let me know", "hope this helps", "in summary, let",
)
_OPINION_MARKERS = ("i think", "i believe", "in my opinion", "probably", "might be")


def split_sentences(answer: str) -> list[str]:
    """Split an answer into sentences, keeping citations attached."""
    if not answer or not answer.strip():
        return []
    # Normalise whitespace/newlines (markdown bullets become separate lines).
    text = re.sub(r"\s+", " ", answer.replace("\n", " ")).strip()
    parts = _SENTENCE_RE.split(text)
    return [p.strip() for p in parts if p.strip()]


def extract_citations(sentence: str) -> list[str]:
    """Citation ids in order, de-duplicated. Supports [c1], [cite:c1], [1]."""
    seen: list[str] = []
    for m in _CITATION_RE.finditer(sentence):
        cid = m.group(1)
        if cid not in seen:
            seen.append(cid)
    return seen


def strip_citations(sentence: str) -> str:
    return re.sub(r"\s+", " ", _CITATION_RE.sub("", sentence)).strip()


def is_factual_claim(sentence: str) -> bool:
    """Heuristic: declarative, substantive sentences are claims.

    Questions, greetings, disclaimers and pure opinions are not gated.
    Deliberately conservative: when unsure, treat it as a claim so a
    human/policy decides, rather than silently passing it.
    """
    plain = strip_citations(sentence).strip()
    if not plain or plain.endswith("?"):
        return False
    low = plain.lower()
    if low.startswith(_NON_CLAIM_PREFIXES):
        return False
    words = re.findall(r"[A-Za-z0-9']+", plain)
    if len(words) < 4:
        return False
    if any(m in low for m in _OPINION_MARKERS) and not re.search(r"\d", plain):
        return False
    return True
