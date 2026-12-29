"""Optional FastAPI surface: pip install 'cliffcast[api]'."""
from __future__ import annotations
try:
    from fastapi import FastAPI
    from pydantic import BaseModel
except ImportError:  # core stays dependency-free
    FastAPI = None

if FastAPI is not None:
    from .audit import audit, train
    from .io import load_history_bundle
    from .model import CliffModel
    from .models import Segment
    import json as _json

    app = FastAPI(title="CliffCast")
    _state = {"model": CliffModel()}

    class Seg(BaseModel):
        start: float; end: float; text: str
        cuts: int = 0; energy_db: float | None = None

    @app.get("/health")
    def health():
        return {"ok": True, "calibrated": _state["model"].calibrated}

    @app.post("/train")
    def train_endpoint(bundle: list[dict]):
        model, metrics = train(load_history_bundle(_json.dumps(bundle)))
        _state["model"] = model
        return metrics

    @app.post("/audit")
    def audit_endpoint(segments: list[Seg]):
        return audit([Segment(**s.model_dump()) for s in segments], _state["model"])
else:
    app = None
