"""Optional FastAPI sidecar: POST /plan, GET /health.

Install with: pip install 'reelcut[api]'  then: uvicorn reelcut.api:app
Planning only over HTTP — rendering stays a local CLI job, so a shared
server never receives or stores anyone's footage.
"""
from __future__ import annotations

from typing import Any

from .captions import to_ass, to_srt
from .models import EditConfig
from .planner import plan_edit
from .transcribe import words_from_payload

try:
    from fastapi import FastAPI, HTTPException
    from pydantic import BaseModel, Field
except ImportError as exc:  # pragma: no cover - exercised only without extra
    raise ImportError("reelcut.api needs the [api] extra: "
                      "pip install 'reelcut[api]'") from exc


class PlanIn(BaseModel):
    words: list[dict[str, Any]] = Field(min_length=1)
    source_duration: float | None = None
    config: dict[str, Any] | None = None


def create_app() -> FastAPI:
    app = FastAPI(title="ReelCut", version="0.1.0")

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/plan")
    def plan(body: PlanIn) -> dict[str, Any]:
        try:
            cfg = EditConfig(**(body.config or {}))
            edit = plan_edit(words_from_payload(body.words),
                             source_duration=body.source_duration, config=cfg)
        except (ValueError, TypeError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return {"plan": edit.to_dict(),
                "ass": to_ass(edit.captions, cfg.width, cfg.height,
                              cfg.caption_style),
                "srt": to_srt(edit.captions)}

    return app


app = create_app()
