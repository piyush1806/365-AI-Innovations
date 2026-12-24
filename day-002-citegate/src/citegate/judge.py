"""Optional LLM entailment judge for claims the deterministic core can't settle.

Offline by default: no judge is constructed unless the caller passes one.
The OpenAI-compatible judge reads its key from the environment only.
"""
from __future__ import annotations

import json
import logging
import os
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Protocol

from .models import Chunk

log = logging.getLogger(__name__)


class JudgeError(RuntimeError):
    pass


@dataclass(frozen=True)
class JudgeVerdict:
    label: str          # "supported" | "contradicted" | "unsupported"
    confidence: float   # 0..1
    rationale: str = ""


class EntailmentJudge(Protocol):
    def judge(self, claim: str, chunks: list[Chunk]) -> JudgeVerdict: ...


class MockJudge:
    """Deterministic judge for tests/demos. Returns a fixed label."""

    def __init__(self, label: str = "supported", confidence: float = 0.9):
        if label not in {"supported", "contradicted", "unsupported"}:
            raise ValueError(f"bad mock label {label!r}")
        self.label, self.confidence = label, confidence
        self.calls: list[str] = []

    def judge(self, claim: str, chunks: list[Chunk]) -> JudgeVerdict:
        self.calls.append(claim)
        return JudgeVerdict(self.label, self.confidence, "mock judge")


_PROMPT = """You verify whether cited evidence supports a claim.
Reply with ONLY JSON: {"label":"supported|contradicted|unsupported","confidence":0.0,"rationale":"..."}
supported = evidence entails the claim; contradicted = evidence says the opposite;
unsupported = evidence does not settle it. Judge only from the evidence."""


class OpenAICompatibleJudge:
    """Works with any OpenAI-compatible /chat/completions endpoint.

    Env: CITEGATE_JUDGE_API_KEY (required), CITEGATE_JUDGE_BASE_URL,
    CITEGATE_JUDGE_MODEL. No key is ever hard-coded or logged.
    """

    def __init__(self, api_key: str | None = None, base_url: str | None = None,
                 model: str | None = None, timeout: float = 20.0):
        self.api_key = api_key or os.environ.get("CITEGATE_JUDGE_API_KEY", "")
        self.base_url = (base_url or os.environ.get(
            "CITEGATE_JUDGE_BASE_URL", "https://api.openai.com/v1")).rstrip("/")
        self.model = model or os.environ.get("CITEGATE_JUDGE_MODEL", "gpt-4o-mini")
        self.timeout = timeout
        if not self.api_key:
            raise JudgeError("CITEGATE_JUDGE_API_KEY is not set")

    def judge(self, claim: str, chunks: list[Chunk]) -> JudgeVerdict:
        evidence = "\n\n".join(f"[{c.id}] {c.text}" for c in chunks)
        payload = json.dumps({
            "model": self.model, "temperature": 0,
            "messages": [{"role": "system", "content": _PROMPT},
                         {"role": "user", "content": f"Claim: {claim}\n\nEvidence:\n{evidence}"}],
        }).encode()
        req = urllib.request.Request(
            f"{self.base_url}/chat/completions", data=payload, method="POST",
            headers={"Content-Type": "application/json",
                     "Authorization": f"Bearer {self.api_key}"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                body = json.loads(resp.read().decode())
            content = body["choices"][0]["message"]["content"]
            parsed = json.loads(content[content.index("{"):content.rindex("}") + 1])
            label = str(parsed["label"]).lower()
            if label not in {"supported", "contradicted", "unsupported"}:
                raise JudgeError(f"judge returned bad label {label!r}")
            return JudgeVerdict(label, float(parsed.get("confidence", 0.5)),
                                str(parsed.get("rationale", ""))[:500])
        except JudgeError:
            raise
        except (urllib.error.URLError, TimeoutError, KeyError, IndexError,
                ValueError, json.JSONDecodeError) as exc:
            log.warning("judge call failed: %s", type(exc).__name__)
            raise JudgeError(f"judge call failed: {type(exc).__name__}") from exc
