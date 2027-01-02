"""FastAPI service wrapping the gate. Optional dependency: pip install -e ".[api]"

Endpoints:
  GET  /health     -> {"status": "ok", ...}
  POST /passports  -> issue a signed passport for a task
  POST /check      -> check a proposed tool call against a passport token

State (budget, provenance, audit) lives in one in-process Gate, so run a
single worker per deployment or accept per-worker budgets. There is no
built-in authentication: keep it on localhost / behind your own gateway,
and protect /passports especially — whoever can issue passports defines
the scope. The signing secret comes from TASKPASSPORT_SECRET.
"""
from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI
from pydantic import BaseModel, Field

from .gate import Gate
from .models import ToolCall
from .passport import create_passport, sign_passport

logger = logging.getLogger("taskpassport.api")

app = FastAPI(title="TaskPassport", version="0.1.0")
gate = Gate()


class PassportRequest(BaseModel):
    task_text: str
    subject: str = "agent"
    ttl_seconds: float = 3600
    budget: int | None = None
    grants: list[dict[str, Any]] = Field(default_factory=list)


class CheckRequest(BaseModel):
    token: str
    call: dict[str, Any]
    # Tool outputs seen during the task, so provenance can be checked.
    untrusted_outputs: list[str] = Field(default_factory=list)
    trusted_outputs: list[str] = Field(default_factory=list)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "taskpassport"}


@app.post("/passports")
def issue(req: PassportRequest) -> dict[str, Any]:
    passport = create_passport(req.task_text, req.grants,
                               subject=req.subject,
                               ttl_seconds=req.ttl_seconds,
                               budget=req.budget)
    return {"token": sign_passport(passport, secret=gate.secret),
            "passport": passport.to_dict()}


@app.post("/check")
def check(req: CheckRequest) -> dict[str, Any]:
    for text in req.untrusted_outputs:
        gate.observe_tool_output(text, trusted=False)
    for text in req.trusted_outputs:
        gate.observe_tool_output(text, trusted=True)
    verdict = gate.check(req.token, ToolCall.from_dict(req.call))
    return verdict.to_dict()
