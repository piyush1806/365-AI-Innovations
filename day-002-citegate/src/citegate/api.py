"""Optional FastAPI sidecar: POST /verify, GET /health.

Install with: pip install 'citegate[api]'  then: uvicorn citegate.api:app
"""
from __future__ import annotations

import os

from .models import Chunk, Policy
from .verifier import CiteGate

try:
    from fastapi import FastAPI, HTTPException
    from pydantic import BaseModel, Field
except ImportError as exc:  # pragma: no cover - exercised only without extra
    raise ImportError("citegate.api needs the [api] extra: pip install 'citegate[api]'") from exc


class ChunkIn(BaseModel):
    id: str
    text: str
    source: str = ""


class PolicyIn(BaseModel):
    min_supported_ratio: float = 0.8
    block_on_contradicted: bool = True
    block_on_missing_citation: bool = True
    max_unsupported: int = 0
    require_citations: bool = True
    repair_mode: str = "strip"


class VerifyIn(BaseModel):
    answer: str = Field(min_length=1)
    chunks: list[ChunkIn]
    policy: PolicyIn | None = None


def create_app() -> FastAPI:
    app = FastAPI(title="CiteGate", version="0.1.0")

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", "judge_configured": bool(
            os.environ.get("CITEGATE_JUDGE_API_KEY"))}

    @app.post("/verify")
    def verify(body: VerifyIn) -> dict:
        try:
            policy = Policy(**body.policy.model_dump()) if body.policy else Policy()
            chunks = [Chunk(c.id, c.text, c.source) for c in body.chunks]
            report = CiteGate(policy=policy).verify(body.answer, chunks)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return report.to_dict()

    return app


app = create_app()
