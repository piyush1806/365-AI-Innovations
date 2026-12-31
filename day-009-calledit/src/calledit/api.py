"""Optional FastAPI surface. Core works without it: pip install '.[api]'"""
from __future__ import annotations
import os
try:
    from fastapi import FastAPI, HTTPException
    from pydantic import BaseModel
except ImportError as e:  # pragma: no cover
    raise SystemExit("FastAPI not installed — pip install '.[api]'") from e
from .ledger import Ledger, LedgerError
from .models import Prediction, Outcome
from .calibration import calibration_report, hook_similarity_score

app = FastAPI(title="CalledIt", version="0.1.0")
ledger = Ledger(os.getenv("CALLEDIT_DB", "calledit.db"))

class CallIn(BaseModel):
    video_id: str; title: str; platform: str = "instagram"; hook: str = ""
    variant: str = ""; p_outperform: float = 0.5
    predicted_views: float | None = None; features: dict[str, float] = {}

class OutcomeIn(BaseModel):
    video_id: str; views: float; likes: float = 0; shares: float = 0
    avg_retention_pct: float | None = None; horizon_hours: float = 168

@app.post("/calls")
def call(body: CallIn):
    try:
        p = ledger.register(Prediction(**body.model_dump()))
    except (LedgerError, ValueError) as e:
        raise HTTPException(409, str(e)) from e
    return {"video_id": p.video_id, "seal": p.seal}

@app.post("/outcomes")
def outcome(body: OutcomeIn):
    try:
        ledger.record_outcome(Outcome(**body.model_dump()))
    except (LedgerError, ValueError) as e:
        raise HTTPException(409, str(e)) from e
    return {"recorded": body.video_id}

@app.get("/report")
def report():
    return calibration_report(ledger.joined())

@app.get("/hook")
def hook(text: str):
    return hook_similarity_score(text, ledger.joined())
