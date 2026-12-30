"""FastAPI app (optional dependency): POST /audit, GET /health."""
from __future__ import annotations

try:
    from fastapi import FastAPI
    from pydantic import BaseModel
except ImportError as exc:  # core + CLI work without the web stack
    raise ImportError("Install the api extra: pip install 'safepost[api]'") from exc

from .audit import audit
from .cli import draft_from_dict

app = FastAPI(title="SafePost", version="0.1.0")


class SegmentIn(BaseModel):
    start: float
    end: float
    text: str


class DraftIn(BaseModel):
    caption: str = ""
    segments: list[SegmentIn] = []
    duration_s: float | None = None
    platform: str = "instagram"
    material_connection: str = "none"
    brand_names: list[str] = []
    platform_paid_label: bool = False
    on_screen_label_seconds: float = 0.0
    category: str = "general"


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/audit")
def audit_endpoint(draft: DraftIn) -> dict:
    return audit(draft_from_dict(draft.model_dump())).to_dict()
