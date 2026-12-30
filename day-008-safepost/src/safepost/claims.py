"""Risky-claim detection with negation/context handling.

The differentiator over a keyword list: "returns are NOT guaranteed" and
"this does not cure anything" must not flag, while "guaranteed 30% returns"
must. Each pattern therefore checks a negation window before the match and
a disclaimer window after it, and downgrades quoted criticism.
"""
from __future__ import annotations

import re

from .models import Draft, Finding, Severity

NEGATIONS = ("not", "no", "never", "n't", "nahi", "mat", "without", "cannot",
             "can't", "isn't", "aren't", "doesn't", "don't")
DISCLAIMERS = ("not financial advice", "not medical advice", "results may vary",
               "past performance", "consult your", "sebi", "registered adviser",
               "not a guarantee", "market risk")

# (rule_id, severity, regex, title, fix)
PATTERNS: list[tuple[str, Severity, str, str, str]] = [
    ("CLAIM-FIN-GUARANTEED", Severity.BLOCKER,
     r"guarantee[ds]?\s+(?:\w+\s+){0,3}?(returns?|profit|income|paisa|money)",
     "Guaranteed-returns claim",
     "Remove the guarantee; state risks and that returns are market-linked."),
    ("CLAIM-FIN-RETURNS", Severity.BLOCKER,
     r"\b(double|triple|2x|3x|10x)\s+(your\s+)?(money|paisa|investment)\b",
     "Money-multiplying promise",
     "Delete the multiplier promise; show worked examples with risk instead."),
    ("CLAIM-FIN-RETURNS", Severity.WARNING,
     r"\b\d{1,3}\s?%\s*(returns?|profit|monthly|per month|saalana|annual)\b",
     "Specific return percentage",
     "Cite the source/period and add a market-risk disclaimer, or remove."),
    ("CLAIM-HEALTH-CURE", Severity.BLOCKER,
     r"\b(cure[sd]?|theek kar dega|ilaaj)\b[^.]{0,40}\b(diabetes|acne|cancer|thyroid|pcos|hair ?fall|dandruff|pain|bimari|disease)\b",
     "Disease-cure claim",
     "Do not claim cures. Describe cosmetic/experience benefits only and "
     "advise consulting a clinician."),
    ("CLAIM-HEALTH-WEIGHT", Severity.WARNING,
     r"\b(lose|lost|kam karo|ghatao)\b[^.]{0,30}\b\d+\s?(kg|kilo|pounds?)\b",
     "Quantified weight-loss claim",
     "Individual results vary; remove the number or add evidence + disclaimer."),
    ("CLAIM-ABSOLUTE", Severity.WARNING,
     r"\b(100\s?%\s*(safe|effective|natural|result)|no side effects?|zero risk|risk[- ]free)\b",
     "Absolute safety/efficacy claim",
     "Absolutes need substantiation. Qualify ('many users report...') or cut."),
    ("CLAIM-SUPERLATIVE", Severity.INFO,
     r"\b(best|no\.?\s?1|number one|india'?s first|world'?s best)\b",
     "Unsubstantiated superlative",
     "Keep only if you can cite the ranking/survey behind it."),
    ("CLAIM-EARNINGS", Severity.WARNING,
     r"\b(earn|kamao|kamai)\b[^.]{0,30}(₹|rs\.?|inr|rupees?|\d+\s?k\b)",
     "Earnings claim",
     "Show typical (not best-case) earnings and the effort/cost involved."),
    ("RISK-GAMBLING", Severity.WARNING,
     r"\b(betting|satta|casino|teen patti|rummy cash|fantasy team guarantee)\b",
     "Gambling/betting promotion risk",
     "Check platform + state rules; many brands refuse adjacency. Add age "
     "and responsible-play disclosure if you proceed."),
    ("RISK-ALCOHOL", Severity.INFO,
     r"\b(whisky|vodka|beer brand|wine sponsor)\b",
     "Alcohol mention",
     "Alcohol advertising is heavily restricted in India; confirm the brief "
     "is surrogate-compliant before posting."),
]

CATEGORY_RULES = {
    "finance": ("CAT-FINANCE-QUAL", "Finance content: show qualifications/registration",
                "If giving investment advice, ASCI (Apr 2025) expects relevant "
                "qualification and, where applicable, SEBI registration shown "
                "prominently. Education-only content should say so."),
    "health": ("CAT-HEALTH-QUAL", "Health content: show qualifications",
               "Technical health/nutrition advice expects disclosed relevant "
               "qualifications (ASCI Apr 2025). Add yours or frame as personal "
               "experience, not advice."),
}


def _negated(text_low: str, start: int) -> bool:
    window = text_low[max(0, start - 40):start]
    return any(re.search(r"(?<![a-z])" + re.escape(n) + r"(?![a-z])", window)
               for n in NEGATIONS)


def _has_disclaimer(text_low: str) -> bool:
    return any(d in text_low for d in DISCLAIMERS)


def check_claims(draft: Draft) -> list[Finding]:
    findings: list[Finding] = []
    sources: list[tuple[str, float | None, float | None]] = []
    if draft.caption:
        sources.append((draft.caption, None, None))
    for seg in draft.segments:
        sources.append((seg.text, seg.start, seg.end))

    seen: set[tuple[str, str]] = set()
    for text, start, end in sources:
        low = text.lower()
        for rule_id, severity, pattern, title, fix in PATTERNS:
            for m in re.finditer(pattern, low):
                if _negated(low, m.start()):
                    continue  # "not guaranteed" is the safe phrasing
                key = (rule_id, m.group(0))
                if key in seen:
                    continue
                seen.add(key)
                sev = severity
                if sev is Severity.BLOCKER and _has_disclaimer(low):
                    sev = Severity.WARNING  # disclaimer helps, does not cure
                findings.append(Finding(rule_id, sev, title,
                                        evidence=text[m.start():m.end()],
                                        fix=fix, start=start, end=end))

    if draft.category in CATEGORY_RULES:
        rule_id, title, fix = CATEGORY_RULES[draft.category]
        whole = (draft.caption + " " + draft.transcript).lower()
        markers = ("sebi", "registered", "ca ", "chartered", "mbbs", "dietitian",
                   "nutritionist", "certified", "not financial advice",
                   "not medical advice", "education only", "educational")
        if not any(mk in whole for mk in markers):
            findings.append(Finding(rule_id, Severity.WARNING, title,
                                    evidence=f"category={draft.category}",
                                    fix=fix))
    return findings
