"""Rule-based intent + spam classification. Transparent, offline, Hinglish-aware.

An LLM can re-label clusters later; rules keep the demand signal auditable and
free. Every label carries the patterns that fired so a creator can disagree.
"""
from __future__ import annotations
import re
from .text import normalize

PATTERNS: dict[str, list[str]] = {
    "confusion": [r"\bsamajh nahi\b", r"\bsamajh nhi\b", r"समझ नहीं", r"\bconfus\w*", r"\bnot clear\b",
                  r"\bgalat\b", r"\bwrong\b", r"\bmistake\b", r"\bdoesn'?t work\b", r"\bkaam nahi\b",
                  r"\berror\b", r"\bkyun nahi\b", r"\bwhy not\b", r"\bdifference\b", r"\bfarak\b"],
    "request": [r"\bvideo banao\b", r"\bbana do\b", r"\bbana dijiye\b", r"वीडियो बनाओ", r"\bpart ?2\b",
                r"\bnext video\b", r"\bplease make\b", r"\bmake a video\b", r"\bchahiye\b", r"चाहिए",
                r"\brequest\b", r"\bcover\b.*\btopic\b", r"\btopic par\b", r"\bpar video\b"],
    "question": [r"\?", r"\bkaise\b", r"\bkab\b", r"\bkyun\b", r"\bkyu\b", r"\bkya\b", r"कैसे", r"क्या",
                 r"कब", r"क्यों", r"\bhow\b", r"\bwhat\b", r"\bwhen\b", r"\bwhy\b", r"\bwhich\b",
                 r"\bshould i\b", r"\bcan i\b", r"\bbatao\b", r"\bbataiye\b", r"बताओ", r"\bsamjhao\b"],
    "complaint": [r"\bboring\b", r"\btoo long\b", r"\bclickbait\b", r"\bbekar\b", r"\bbakwaas\b",
                  r"\baudio\b.*\b(bad|kharab)\b", r"\bquality\b.*\b(bad|kharab)\b"],
    "praise": [r"\bgreat\b", r"\bawesome\b", r"\bbest\b", r"\bthank\w*", r"\bshukriya\b", r"\bdhanyavad\b",
               r"\bbadhiya\b", r"\bmast\b", r"\bzabardast\b", r"धन्यवाद", r"बढ़िया"],
}
SPAM = [r"https?://", r"\bwhatsapp\b.*\b\d{5,}", r"\btelegram\b.*\b(join|channel)\b",
        r"\b(earn|kamai)\b.*\b(per day|roz|daily)\b", r"\bfree\b.*\b(course|ebook|pdf)\b.*\b(link|bio)\b",
        r"\bsubscribe to my\b", r"\bcheck my channel\b", r"(.)\1{7,}"]
DEMAND_INTENTS = ("question", "request", "confusion")

def classify(text: str) -> tuple[str, list[str]]:
    t = normalize(text)
    for pat in SPAM:
        if re.search(pat, t):
            return "spam", [pat]
    # Confusion outranks question: "samajh nahi aaya, kaise?" is a fix-this signal.
    for intent in ("confusion", "request", "question", "complaint", "praise"):
        hits = [p for p in PATTERNS[intent] if re.search(p, t)]
        if hits:
            return intent, hits
    return "other", []
