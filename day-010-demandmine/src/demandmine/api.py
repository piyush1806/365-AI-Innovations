"""Optional FastAPI surface. Localhost only — no auth is built in."""
from __future__ import annotations
from .engine import analyze, render_markdown
from .models import Comment

try:
    from pydantic import BaseModel

    class AnalyzeIn(BaseModel):
        comments: list[dict]
        catalog: list[dict] = []
        top_n: int = 10
        threshold: float = 0.30
except ImportError:  # core works without FastAPI/pydantic installed
    AnalyzeIn = None  # type: ignore

def create_app():
    from fastapi import FastAPI
    app = FastAPI(title="DemandMine", version="0.1.0")

    @app.get("/health")
    def health(): return {"ok": True}

    @app.post("/analyze")
    def run(body: AnalyzeIn):
        report = analyze([Comment.from_dict(c) for c in body.comments], body.catalog,
                         top_n=body.top_n, threshold=body.threshold)
        return {"report": report.to_dict(), "markdown": render_markdown(report)}
    return app

try:
    app = create_app()
except ImportError:
    app = None
