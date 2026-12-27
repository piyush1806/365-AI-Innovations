"""DSP chain: rumble cut -> spectral denoise (strength-blended) -> gentle
compression -> loudness normalise -> peak limiter. All offline, no keys."""
from __future__ import annotations
import logging
import numpy as np
from .audio import Audio
from .analysis import loudness_estimate_lufs

log = logging.getLogger("cleartake.dsp")

def remove_dc_and_rumble(x: np.ndarray, sr: int, cutoff_hz: float = 70.0) -> np.ndarray:
    """One-pole high-pass per channel (kills DC, mic handling, AC rumble)."""
    if cutoff_hz <= 0: return x - x.mean(axis=0, keepdims=True)
    rc = 1.0 / (2 * np.pi * cutoff_hz); dt = 1.0 / sr; a = rc / (rc + dt)
    y = np.empty_like(x, dtype=np.float64); prev_in = np.zeros(x.shape[1]); prev_out = np.zeros(x.shape[1])
    xf = x.astype(np.float64)
    for i in range(len(xf)):  # simple loop; fine for speech lengths, vectorised elsewhere
        prev_out = a * (prev_out + xf[i] - prev_in); prev_in = xf[i]; y[i] = prev_out
    return y.astype(np.float32)

def spectral_denoise_channel(x: np.ndarray, sr: int, strength: float = 0.8,
                             n_fft: int = 2048, floor_db: float = -18.0) -> np.ndarray:
    """Wiener-style spectral gating. Noise profile = mean magnitude of the
    quietest 15% of frames (assumes some pauses — true for speech)."""
    if strength <= 0 or len(x) < n_fft: return x.copy()
    hop = n_fft // 4; win = np.hanning(n_fft).astype(np.float64)
    padded = np.pad(x.astype(np.float64), n_fft // 2, mode="reflect")
    frames = np.lib.stride_tricks.sliding_window_view(padded, n_fft)[::hop]
    spec = np.fft.rfft(frames * win, axis=1); mag = np.abs(spec)
    frame_energy = mag.mean(axis=1)
    quiet = frame_energy <= np.percentile(frame_energy, 15)
    noise = mag[quiet].mean(axis=0) if quiet.any() else np.percentile(mag, 10, axis=0)
    floor = 10 ** (floor_db / 20)
    gain = np.maximum(1.0 - strength * (noise ** 2) / (mag ** 2 + 1e-12), floor)
    # smooth gain over time to avoid musical noise
    gain = np.apply_along_axis(lambda c: np.convolve(c, [0.25, 0.5, 0.25], mode="same"), 0, gain)
    cleaned = np.fft.irfft(spec * gain, n=n_fft, axis=1) * win
    out = np.zeros(len(padded)); norm = np.zeros(len(padded))
    for i, frame in enumerate(cleaned):
        s = i * hop; out[s:s + n_fft] += frame; norm[s:s + n_fft] += win ** 2
    out /= np.maximum(norm, 1e-8)
    return out[n_fft // 2: n_fft // 2 + len(x)].astype(np.float32)

def denoise(audio: Audio, strength: float = 0.8) -> Audio:
    """Strength is a dry/wet blend knob (the control Adobe's free tier lacks):
    0 = original, 1 = fully denoised. Blending avoids the robotic artefacts
    of full-strength resynthesis on already-decent recordings."""
    strength = float(np.clip(strength, 0.0, 1.0))
    if strength == 0: return Audio(audio.samples.copy(), audio.sample_rate)
    wet = np.stack([spectral_denoise_channel(audio.samples[:, c], audio.sample_rate, 1.0)
                    for c in range(audio.channels)], axis=1)
    return Audio(((1 - strength) * audio.samples + strength * wet).astype(np.float32), audio.sample_rate)

def compress(audio: Audio, threshold_db: float = -18.0, ratio: float = 3.0) -> Audio:
    mono = np.max(np.abs(audio.samples), axis=1).astype(np.float64)
    sr = audio.sample_rate
    atk, rel = np.exp(-1 / (0.005 * sr)), np.exp(-1 / (0.15 * sr))
    env = np.empty_like(mono); e = 0.0
    for i, v in enumerate(mono):
        coeff = atk if v > e else rel; e = coeff * e + (1 - coeff) * v; env[i] = e
    env_db = 20 * np.log10(env + 1e-12)
    over = np.maximum(env_db - threshold_db, 0.0)
    gain_db = -over * (1 - 1 / ratio)
    gain = (10 ** (gain_db / 20)).astype(np.float32)[:, None]
    return Audio((audio.samples * gain).astype(np.float32), sr)

def limit(audio: Audio, ceiling_db: float = -1.0) -> Audio:
    ceiling = 10 ** (ceiling_db / 20)
    peak = float(np.max(np.abs(audio.samples))) if len(audio.samples) else 0.0
    if peak <= ceiling: return audio
    # lookahead-free soft approach: scale only if needed, then hard-clip guard
    scaled = audio.samples * (ceiling / peak)
    return Audio(np.clip(scaled, -ceiling, ceiling).astype(np.float32), audio.sample_rate)

def normalise_loudness(audio: Audio, target_lufs: float, ceiling_db: float = -1.0,
                       max_gain_db: float = 24.0) -> tuple[Audio, float]:
    current = loudness_estimate_lufs(audio)
    gain_db = float(np.clip(target_lufs - current, -max_gain_db, max_gain_db))
    gained = Audio((audio.samples * (10 ** (gain_db / 20))).astype(np.float32), audio.sample_rate)
    return limit(gained, ceiling_db), gain_db
