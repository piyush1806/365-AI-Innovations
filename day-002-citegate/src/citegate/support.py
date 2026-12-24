"""Deterministic support scoring: lexical containment + hard fact checks.

This is the offline core. It cannot do semantic entailment (that is what the
optional LLM judge in judge.py is for), but it catches the failures that
matter most at runtime and that an LLM judge is too slow/costly to gate on:
citations to the wrong chunk, invented numbers/dates, flipped negation.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

STOPWORDS = frozenset("""
a an the and or but if then else of at by for with about into through after
over between out against during without before under around among is are was
were be been being have has had do does did will would shall should can could
may might must i you he she it we they this that these those as to in on from
not no nor so than too very just also
""".split())

_NEGATIONS = {"not", "no", "never", "none", "cannot", "n't", "without",
              "fails", "failed", "unable", "ineligible", "excluded"}
_NUMBER_RE = re.compile(r"\d[\d,]*(?:\.\d+)?\s*(?:%|percent|crore|lakh|million|billion|k)?", re.I)
_TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9'\-]*")
_ENTITY_RE = re.compile(r"(?<![.!?]\s)(?<!^)\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+)+)\b")


def _stem(token: str) -> str:
    for suffix in ("ing", "edly", "ed", "es", "s"):
        if len(token) > len(suffix) + 3 and token.endswith(suffix):
            return token[: -len(suffix)]
    return token


def content_tokens(text: str) -> set[str]:
    return {_stem(t) for t in _TOKEN_RE.findall(text.lower())
            if t not in STOPWORDS and len(t) > 2}


def extract_numbers(text: str) -> set[str]:
    """Normalised numeric facts: '1,200' -> '1200', '12%' -> '12%'."""
    out: set[str] = set()
    for raw in _NUMBER_RE.findall(text):
        norm = raw.lower().replace(",", "").replace(" ", "").replace("percent", "%")
        if norm:
            out.add(norm)
    return out


def extract_entities(text: str) -> set[str]:
    """Multi-word capitalised entities, excluding sentence-initial words."""
    return {m.group(1).lower() for m in _ENTITY_RE.finditer(text)}


def has_negation(text: str) -> bool:
    low = text.lower()
    return any(n in low.split() or n in low for n in _NEGATIONS)


@dataclass
class SupportResult:
    score: float                       # containment of claim tokens in chunk
    number_mismatches: set[str] = field(default_factory=set)
    missing_entities: set[str] = field(default_factory=set)
    negation_mismatch: bool = False


def score_support(claim: str, chunk_text: str) -> SupportResult:
    claim_tokens = content_tokens(claim)
    if not claim_tokens:
        return SupportResult(score=0.0)
    chunk_tokens = content_tokens(chunk_text)
    score = len(claim_tokens & chunk_tokens) / len(claim_tokens)

    claim_numbers = extract_numbers(claim)
    chunk_numbers = extract_numbers(chunk_text)
    # A bare number also matches the same number with a unit, and vice versa.
    def covered(n: str) -> bool:
        base = re.sub(r"(%|crore|lakh|million|billion|k)$", "", n)
        return any(re.sub(r"(%|crore|lakh|million|billion|k)$", "", c) == base
                   for c in chunk_numbers)
    mismatches = {n for n in claim_numbers if not covered(n)}

    missing_entities = {e for e in extract_entities(claim)
                        if e not in chunk_text.lower()}

    negation_mismatch = has_negation(claim) != has_negation(chunk_text)
    return SupportResult(score=round(score, 4), number_mismatches=mismatches,
                         missing_entities=missing_entities,
                         negation_mismatch=negation_mismatch)
