"""Demo: synthesise a noisy, quiet voice recording, clean it, print the A/B report.
No API keys, no downloads. Run: python examples/demo.py"""
import sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from cleartake import Audio, CleanConfig, clean, report_markdown, write_wav

SR = 16000; rng = np.random.default_rng(3); t = np.arange(SR * 6) / SR
env = (np.sin(2 * np.pi * 0.4 * t) > -0.2).astype(float)
voice = 0.07 * env * (np.sin(2*np.pi*130*t) + 0.5*np.sin(2*np.pi*260*t) + 0.25*np.sin(2*np.pi*1100*t))
fan = 0.025 * rng.standard_normal(len(t)) + 0.04 * np.sin(2*np.pi*50*t)  # fan + mains hum
src = Audio((voice + fan).astype(np.float32).reshape(-1, 1), SR)
write_wav("demo_before.wav", src)
result = clean(src, CleanConfig(preset="youtube", strength=0.85))
write_wav("demo_after.wav", result.audio)
print(report_markdown(result, CleanConfig(preset="youtube", strength=0.85)))
print("Wrote demo_before.wav / demo_after.wav")
