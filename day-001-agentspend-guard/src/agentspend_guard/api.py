"""Optional FastAPI service. Install: pip install 'agentspend-guard[api]'"""
from __future__ import annotations
import os
try:
    from fastapi import FastAPI, HTTPException
    from pydantic import BaseModel
except ImportError as e:  # pragma: no cover
    raise ImportError("FastAPI extra not installed: pip install 'agentspend-guard[api]'") from e
from .core import Budget, BudgetExceeded, SpendGuard
app=FastAPI(title="AgentSpend Guard",version="0.1.0")
_guard=SpendGuard(Budget(max_cost=os.getenv("AGENTSPEND_MAX_COST","5.00"),
    max_tokens=int(os.getenv("AGENTSPEND_MAX_TOKENS","200000"))))
class ReserveIn(BaseModel):
    label: str; cost: str; tokens: int=0; parent_id: str|None=None
class CommitIn(BaseModel):
    actual_cost: str|None=None; actual_tokens: int|None=None
@app.get("/health")
def health(): return {"status":"ok"}
@app.get("/budget")
def budget(): return _guard.snapshot()
@app.post("/reserve",status_code=201)
def reserve(body: ReserveIn):
    try: return _guard.reserve(body.label,body.cost,body.tokens,body.parent_id).to_dict()
    except BudgetExceeded as e: raise HTTPException(402,{"reason":e.reason,"remaining":str(e.remaining)})
    except ValueError as e: raise HTTPException(422,str(e))
@app.post("/commit/{rid}")
def commit(rid: str, body: CommitIn):
    try: return _guard.commit(rid,body.actual_cost,body.actual_tokens).to_dict()
    except KeyError as e: raise HTTPException(404,str(e))
    except ValueError as e: raise HTTPException(409,str(e))
@app.post("/release/{rid}")
def release(rid: str):
    try: return _guard.release(rid).to_dict()
    except KeyError as e: raise HTTPException(404,str(e))
    except ValueError as e: raise HTTPException(409,str(e))
