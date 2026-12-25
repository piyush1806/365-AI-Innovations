"""Human/agent-readable explanation of a verdict.

Offline by default (deterministic template). If QUERYGATE_LLM=1 and
OPENAI_API_KEY are set, an OpenAI-compatible chat endpoint rewrites the
explanation — the *decision* never depends on the LLM. No key is ever
hardcoded or logged.
"""
from __future__ import annotations

import json
import logging
import os
import urllib.request

from .models import Verdict

log = logging.getLogger("querygate.explain")


def explain_offline(verdict: Verdict) -> str:
    lines = [f"Decision: {verdict.decision.value} (score {verdict.score}/100).",
             f"Estimated scan {verdict.estimate.scanned_rows:,.0f} rows, "
             f"output {verdict.estimate.output_rows:,.0f} rows, "
             f"join fan-out x{verdict.estimate.fanout:g}."]
    if not verdict.findings:
        lines.append("No policy findings. Run the rewritten SQL on a read-only role.")
    for f in verdict.findings:
        lines.append(f"- [{f.severity.value}] {f.code}: {f.message}"
                     + (f" Fix: {f.suggestion}" if f.suggestion else ""))
    if verdict.rewritten_sql:
        lines.append(f"Safe rewrite: {verdict.rewritten_sql}")
    return "\n".join(lines)


def explain(verdict: Verdict, sql: str) -> str:
    """Template explanation, optionally polished by an LLM if configured."""
    base = explain_offline(verdict)
    if os.getenv("QUERYGATE_LLM") != "1" or not os.getenv("OPENAI_API_KEY"):
        return base
    try:  # pragma: no cover - network path, exercised only when configured
        payload = json.dumps({
            "model": os.getenv("QUERYGATE_LLM_MODEL", "gpt-4o-mini"),
            "messages": [
                {"role": "system", "content":
                 "Rewrite this SQL guardrail verdict for a data agent in <=120 words. "
                 "Do not change the decision or invent findings."},
                {"role": "user", "content": f"SQL:\n{sql}\n\nVerdict:\n{base}"}],
            "temperature": 0}).encode()
        req = urllib.request.Request(
            os.getenv("QUERYGATE_LLM_BASE_URL", "https://api.openai.com/v1")
            + "/chat/completions", data=payload,
            headers={"Content-Type": "application/json",
                     "Authorization": f"Bearer {os.environ['OPENAI_API_KEY']}"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.load(resp)
        return data["choices"][0]["message"]["content"].strip()
    except Exception as exc:  # fall back, never fail the gate on explanation
        log.warning("LLM explanation failed (%s); using offline template", type(exc).__name__)
        return base
