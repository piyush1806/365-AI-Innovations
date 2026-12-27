"""Diagnosis: what is wrong with this recording, in numbers a creator can act on."""
from __future__ import annotations
import numpy as np
from .audio import Audio

def _db(x: float) -> float:
    return float(20 * np.log10(max(x, 1e-12)))

def frame_rms(mono: np.ndarray, sr: int, frame_ms: int = 50) -> np.ndarray:
    n = max(1, int(sr * frame_ms / 1000))
    frames = mono[: len(mono) // n * n].reshape(-1, n) if len(mono) >= n else mono.reshape(1, -1)
    return np.sqrt(np.mean(frames.astype(np.float64) ** 2, axis=1) + 1e-18)

def loudness_estimate_lufs(audio: Audio) -> float:
    """Gated-RMS loudness estimate (NOT a certified BS.1770 meter).

    400 ms blocks, absolute gate -70, relative gate -10 LU below ungated mean,
    -0.691 offset. Close enough to hit platform targets within ~1 LU for speech;
    the report labels it an estimate.
    """
    mono = audio.mono().astype(np.float64)
    n = max(1, int(audio.sample_rate * 0.4)); hop = max(1, n // 4)
    if len(mono) < n:
        return _db(float(np.sqrt(np.mean(mono ** 2) + 1e-18))) - 0.691
    blocks = np.lib.stride_tricks.sliding_window_view(mono, n)[::hop]
    ms = np.mean(blocks ** 2, axis=1)
    loud = -0.691 + 10 * np.log10(ms + 1e-18)
    keep = loud > -70
    if not keep.any(): return float(loud.max()) if len(loud) else -70.0
    ungated = -0.691 + 10 * np.log10(np.mean(ms[keep]) + 1e-18)
    keep &= loud > ungated - 10
    return float(-0.691 + 10 * np.log10(np.mean(ms[keep]) + 1e-18))

def analyse(audio: Audio) -> dict:
    mono = audio.mono().astype(np.float64)
    rms = float(np.sqrt(np.mean(mono ** 2) + 1e-18))
    peak = float(np.max(np.abs(audio.samples))) if len(audio.samples) else 0.0
    fr = frame_rms(mono, audio.sample_rate)
    noise_floor = float(np.percentile(fr, 10)) if len(fr) else rms
    speech = float(np.percentile(fr, 90)) if len(fr) else rms
    clipping = float(np.mean(np.abs(audio.samples) >= 0.999)) if len(audio.samples) else 0.0
    silence = float(np.mean(fr < 10 ** (-50 / 20))) if len(fr) else 0.0
    issues = []
    if clipping > 0.0001: issues.append(f"clipping on {clipping*100:.2f}% of samples — re-record lower or accept distortion")
    if _db(speech) - _db(noise_floor) < 15: issues.append("low speech-to-noise ratio (<15 dB) — denoise will help, a quieter room helps more")
    if abs(float(np.mean(mono))) > 0.01: issues.append("DC offset present — removed automatically")
    if silence > 0.35: issues.append(f"{silence*100:.0f}% near-silence — consider a filler/silence cut (see ReelCut, Day 4)")
    lufs = loudness_estimate_lufs(audio)
    if lufs < -20: issues.append(f"quiet ({lufs:.1f} LUFS est.) — platforms will turn it up and raise the noise with it")
    if lufs > -11: issues.append(f"very loud ({lufs:.1f} LUFS est.) — platforms will turn it down")
    return {
        "duration_s": round(audio.duration_s, 3), "sample_rate": audio.sample_rate,
        "channels": audio.channels, "rms_dbfs": round(_db(rms), 2),
        "peak_dbfs": round(_db(peak), 2), "noise_floor_dbfs": round(_db(noise_floor), 2),
        "speech_level_dbfs": round(_db(speech), 2),
        "snr_db_est": round(_db(speech) - _db(noise_floor), 2),
        "clipping_fraction": round(clipping, 6), "silence_fraction": round(silence, 4),
        "dc_offset": round(float(np.mean(mono)), 6),
        "loudness_lufs_est": round(lufs, 2), "issues": issues,
    }
