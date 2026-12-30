"""Optional LLM rewording adapter. Offline mock by default: no key, no call.

Set SAFEPOST_LLM_API_KEY + SAFEPOST_LLM_MODEL to enable a real provider
adapter in your fork; the deterministic audit never depends on it.
"""
from __future__ import annotations

import os


class MockRewriter:
    """Template-based safer rewording; runs fully offline."""

    def rewrite(self, claim: str) -> str:
        return (f"Safer framing: share your experience and evidence instead of "
                f"promising an outcome — e.g. replace '{claim}' with what you "
                f"personally observed, over what period, with risks noted.")


def get_rewriter():
    if os.environ.get("SAFEPOST_LLM_API_KEY"):
        # Intentionally not implemented: bring your own provider call here.
        raise NotImplementedError(
            "LLM key set but no provider adapter bundled; use MockRewriter "
            "or implement rewrite() against your provider.")
    return MockRewriter()
