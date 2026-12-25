"""Optional FastAPI sidecar: POST /check, GET /health.

Install with: pip install 'querygate[api]'  then: uvicorn querygate.api:app
The core gate has zero dependencies; this module is only an HTTP wrapper.
"""
from __future__ import annotations

from typing import Any

from .explain import explain
from .guard import QueryGate

try:
    from fastapi import FastAPI
    from pydantic import BaseModel, Field
except ImportError as exc:  # pragma: no cover - exercised only without extra
    raise ImportError("querygate.api needs the [api] extra: pip install 'querygate[api]'") from exc


class CheckIn(BaseModel):
    sql: str = Field(min_length=1)
    schema_: dict[str, Any] | None = Field(default=None, alias="schema")
    policy: dict[str, Any] | None = None

    model_config = {"populate_by_name": True}


def create_app() -> FastAPI:
    app = FastAPI(title="QueryGate", version="0.1.0")

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/check")
    def check(body: CheckIn) -> dict[str, Any]:
        verdict = QueryGate(schema=body.schema_, policy=body.policy).check(body.sql)
        out = verdict.to_dict()
        out["explanation"] = explain(verdict, body.sql)
        return out

    return app


app = create_app()
