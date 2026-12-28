"""Optional FastAPI surface. Core works without it (offline, no keys).

An LLM hook-rewriter can be plugged in via HOOKFRAME_LLM_URL later; the
deterministic miner is the default and the fallback, so nothing here
needs a key to run or test.
"""
from __future__ import annotations
import os
from .hooks import extract_hooks

try:
    from fastapi import FastAPI
    from pydantic import BaseModel
except ImportError:  # pragma: no cover
    FastAPI = None

if FastAPI is not None:
    app = FastAPI(title="HookFrame", version="0.1.0")

    class HookRequest(BaseModel):
        transcript: str
        title: str = ""

    @app.get("/health")
    def health():
        return {"ok": True, "llm_configured": bool(os.environ.get("HOOKFRAME_LLM_URL"))}

    @app.post("/hooks")
    def hooks(req: HookRequest):
        return {"hooks": [h.to_dict() for h in extract_hooks(req.transcript, req.title)]}
else:  # pragma: no cover
    app = None
