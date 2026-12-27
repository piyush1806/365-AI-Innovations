"""Optional FastAPI surface (pip install cleartake[api]). Upload stays on your machine."""
from __future__ import annotations
import tempfile
from pathlib import Path
try:
    from fastapi import FastAPI, File, UploadFile
    from fastapi.responses import FileResponse, JSONResponse
except ImportError as exc:  # pragma: no cover
    raise RuntimeError("FastAPI not installed: pip install 'cleartake[api]'") from exc
from .pipeline import CleanConfig, clean_file

app = FastAPI(title="ClearTake", version="0.1.0")

@app.get("/health")
def health(): return {"ok": True}

@app.post("/clean")
async def clean_endpoint(file: UploadFile = File(...), preset: str = "youtube", strength: float = 0.8):
    suffix = Path(file.filename or "in.wav").suffix or ".wav"
    with tempfile.TemporaryDirectory() as td:
        src, dst = Path(td) / f"in{suffix}", Path(td) / f"out{suffix}"
        src.write_bytes(await file.read())
        result = clean_file(src, dst, CleanConfig(preset=preset, strength=strength))
        return JSONResponse({"before": result.before, "after": result.after,
                             "applied_gain_db": result.applied_gain_db, "backend": result.backend_used})
