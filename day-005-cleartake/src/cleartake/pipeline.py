"""End-to-end pipeline + optional DeepFilterNet backend hook + video remux."""
from __future__ import annotations
import logging, shutil, subprocess, tempfile
from dataclasses import dataclass, field
from pathlib import Path
import numpy as np
from .audio import Audio, read_wav, write_wav
from .analysis import analyse
from . import dsp

log = logging.getLogger("cleartake")

PRESETS = {  # platform loudness targets (LUFS, integrated)
    "youtube": -14.0, "reels": -14.0, "tiktok": -14.0,
    "podcast": -16.0, "spotify": -14.0, "broadcast": -23.0, "none": None,
}

@dataclass
class CleanConfig:
    preset: str = "youtube"
    strength: float = 0.8          # denoise dry/wet blend 0..1
    rumble_hz: float = 70.0
    compress: bool = True
    ceiling_db: float = -1.0
    backend: str = "spectral"      # or "deepfilternet" if the binary is installed

@dataclass
class CleanResult:
    audio: Audio
    before: dict
    after: dict
    applied_gain_db: float
    backend_used: str
    warnings: list = field(default_factory=list)

def _deepfilternet(audio: Audio) -> Audio | None:
    """Use the MIT DeepFilterNet binary if present; else return None (honest fallback)."""
    exe = shutil.which("deep-filter")
    if not exe: return None
    with tempfile.TemporaryDirectory() as td:
        src, outdir = Path(td) / "in.wav", Path(td) / "out"; outdir.mkdir()
        write_wav(src, audio)
        subprocess.run([exe, str(src), "-o", str(outdir)], check=True, capture_output=True, timeout=3600)
        outs = list(outdir.glob("*.wav"))
        return read_wav(outs[0]) if outs else None

def clean(audio: Audio, cfg: CleanConfig | None = None) -> CleanResult:
    cfg = cfg or CleanConfig()
    if cfg.preset not in PRESETS: raise ValueError(f"unknown preset {cfg.preset!r}; choose {sorted(PRESETS)}")
    before = analyse(audio); warnings = []
    x = Audio(dsp.remove_dc_and_rumble(audio.samples, audio.sample_rate, cfg.rumble_hz), audio.sample_rate)
    backend = "spectral"
    if cfg.backend == "deepfilternet":
        wet = _deepfilternet(x)
        if wet is None:
            warnings.append("deep-filter binary not found; fell back to built-in spectral denoise")
        else:
            s = float(np.clip(cfg.strength, 0, 1)); n = min(len(x.samples), len(wet.samples))
            blended = (1 - s) * x.samples[:n] + s * wet.samples[:n, :x.channels]
            x = Audio(blended.astype(np.float32), x.sample_rate); backend = "deepfilternet"
    if backend == "spectral":
        x = dsp.denoise(x, cfg.strength)
    if cfg.compress: x = dsp.compress(x)
    gain = 0.0; target = PRESETS[cfg.preset]
    if target is not None:
        x, gain = dsp.normalise_loudness(x, target, cfg.ceiling_db)
    else:
        x = dsp.limit(x, cfg.ceiling_db)
    after = analyse(x)
    log.info("cleaned: SNR %.1f->%.1f dB, LUFS %.1f->%.1f", before["snr_db_est"], after["snr_db_est"],
             before["loudness_lufs_est"], after["loudness_lufs_est"])
    return CleanResult(x, before, after, round(gain, 2), backend, warnings)

def clean_file(src: str | Path, dst: str | Path, cfg: CleanConfig | None = None) -> CleanResult:
    src, dst = Path(src), Path(dst)
    if src.suffix.lower() in {".mp4", ".mov", ".mkv", ".webm"}:
        return _clean_video(src, dst, cfg)
    if src.suffix.lower() != ".wav":
        # any audio format ffmpeg can read -> wav -> clean -> requested container
        with tempfile.TemporaryDirectory() as td:
            tmp_in, tmp_out = Path(td) / "in.wav", Path(td) / "out.wav"
            _ffmpeg(["-i", str(src), "-vn", str(tmp_in)])
            result = clean(read_wav(tmp_in), cfg); write_wav(tmp_out, result.audio)
            _ffmpeg(["-i", str(tmp_out), str(dst)])
            return result
    result = clean(read_wav(src), cfg); write_wav(dst, result.audio); return result

def _ffmpeg(args: list[str]) -> None:
    if not shutil.which("ffmpeg"): raise RuntimeError("ffmpeg not found on PATH (needed for non-WAV / video files)")
    subprocess.run(["ffmpeg", "-y", "-v", "error", *args], check=True, capture_output=True, timeout=3600)

def _clean_video(src: Path, dst: Path, cfg: CleanConfig | None) -> CleanResult:
    """The gap Adobe's free tier leaves: video in, video out, picture untouched
    (stream copy), only the voice track is cleaned and loudness-matched."""
    with tempfile.TemporaryDirectory() as td:
        tmp_in, tmp_out = Path(td) / "in.wav", Path(td) / "out.wav"
        _ffmpeg(["-i", str(src), "-vn", "-ac", "2", str(tmp_in)])
        result = clean(read_wav(tmp_in), cfg); write_wav(tmp_out, result.audio)
        _ffmpeg(["-i", str(src), "-i", str(tmp_out), "-map", "0:v", "-map", "1:a",
                 "-c:v", "copy", "-c:a", "aac", "-shortest", str(dst)])
        return result

def report_markdown(result: CleanResult, cfg: CleanConfig) -> str:
    b, a = result.before, result.after
    rows = [("SNR est. (dB)", "snr_db_est"), ("Noise floor (dBFS)", "noise_floor_dbfs"),
            ("Loudness (LUFS est.)", "loudness_lufs_est"), ("Peak (dBFS)", "peak_dbfs"),
            ("RMS (dBFS)", "rms_dbfs")]
    lines = [f"# ClearTake report — preset `{cfg.preset}`, strength {cfg.strength}, backend `{result.backend_used}`", "",
             "| Metric | Before | After |", "|---|---|---|"]
    lines += [f"| {label} | {b[k]} | {a[k]} |" for label, k in rows]
    lines += ["", f"Applied loudness gain: {result.applied_gain_db} dB. Loudness is a gated-RMS estimate, not a certified BS.1770 measurement."]
    if b["issues"]: lines += ["", "## Diagnosis (before)"] + [f"- {i}" for i in b["issues"]]
    if result.warnings: lines += ["", "## Warnings"] + [f"- {w}" for w in result.warnings]
    return "\n".join(lines) + "\n"
