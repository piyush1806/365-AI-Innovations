"""Semantic inspector: does this call look like the user's task?

Offline default is a lexical TF cosine between the task text and the call
description (intent + tool + resource + args). It is deliberately weak —
a tripwire, not a judge — so the gate never lets it be the sole reason to
deny a low-risk call; it only escalates (needs_approval) at high risk or
adds a warning otherwise. That avoids false-positive denials from wording.

Optional LLM hook: set TASKPASSPORT_INSPECTOR=llm and pass ``llm_hook`` (a
callable ``(task_text, call_text) -> float`` in [0, 1]) to Inspector/Gate,
e.g. wrapping your own model call. With no hook configured the inspector
falls back to offline mode and logs a warning. No network call is made by
this module itself, and no API key is read here.
"""
from __future__ import annotations

import logging
import math
import os
import re
from collections import Counter
from typing import Callable

logger = logging.getLogger("taskpassport.inspector")

_STOPWORDS = {
    "the", "a", "an", "to", "of", "and", "or", "for", "in", "on", "at",
    "is", "it", "this", "that", "with", "from", "by", "as", "be", "please",
}
_TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9._%+\-]*")


def tokenise(text: str) -> list[str]:
    return [t for t in _TOKEN_RE.findall((text or "").lower())
            if t not in _STOPWORDS and len(t) > 1]


def cosine_similarity(text_a: str, text_b: str) -> float:
    """TF cosine similarity in [0, 1]; 0 when either side has no tokens."""
    counts_a, counts_b = Counter(tokenise(text_a)), Counter(tokenise(text_b))
    if not counts_a or not counts_b:
        return 0.0
    # IDF over the two documents: terms in both docs weigh less than terms
    # unique to one side is wrong here — shared terms are the signal — so
    # use plain term frequency with sublinear scaling.
    def vec(counts: Counter) -> dict[str, float]:
        return {t: 1.0 + math.log(c) for t, c in counts.items()}

    va, vb = vec(counts_a), vec(counts_b)
    dot = sum(va[t] * vb[t] for t in va.keys() & vb.keys())
    norm = math.sqrt(sum(v * v for v in va.values())) * \
        math.sqrt(sum(v * v for v in vb.values()))
    return dot / norm if norm else 0.0


class Inspector:
    def __init__(self, threshold: float = 0.05,
                 llm_hook: Callable[[str, str], float] | None = None,
                 mode: str | None = None):
        self.threshold = threshold
        self.llm_hook = llm_hook
        self.mode = (mode or os.environ.get("TASKPASSPORT_INSPECTOR")
                     or "offline").lower()

    def similarity(self, task_text: str, call_text: str) -> float:
        if self.mode == "llm":
            if self.llm_hook is not None:
                try:
                    score = float(self.llm_hook(task_text, call_text))
                    return max(0.0, min(1.0, score))
                except Exception:
                    logger.exception("LLM inspector hook failed; "
                                     "falling back to offline cosine")
            else:
                logger.warning("TASKPASSPORT_INSPECTOR=llm but no llm_hook "
                               "configured; using offline cosine (mock)")
        return cosine_similarity(task_text, call_text)

    def is_low(self, task_text: str, call_text: str) -> tuple[bool, float]:
        score = self.similarity(task_text, call_text)
        return score < self.threshold, score
