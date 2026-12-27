import sys, unittest
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from cleartake import Audio, analyse, clean, CleanConfig, read_wav, write_wav, report_markdown
from cleartake import dsp
from cleartake.cli import main as cli_main

SR = 16000
def noisy_speech(seconds=4.0, noise=0.03, level=0.25, seed=7):
    """Speech-like: harmonic bursts with pauses + constant fan noise."""
    rng = np.random.default_rng(seed); t = np.arange(int(SR * seconds)) / SR
    env = (np.sin(2 * np.pi * 0.5 * t) > 0).astype(float)  # talk / pause
    voice = level * env * (np.sin(2*np.pi*140*t) + 0.5*np.sin(2*np.pi*280*t) + 0.3*np.sin(2*np.pi*900*t))
    return Audio((voice + noise * rng.standard_normal(len(t))).astype(np.float32).reshape(-1, 1), SR)

class TestAnalysis(unittest.TestCase):
    def test_detects_noise_and_quiet(self):
        a = analyse(noisy_speech(level=0.05))
        self.assertLess(a["snr_db_est"], 25); self.assertTrue(a["issues"])
    def test_clipping_detected(self):
        x = Audio(np.ones((SR, 1), dtype=np.float32), SR)
        self.assertGreater(analyse(x)["clipping_fraction"], 0.9)
    def test_wav_roundtrip(self):
        import tempfile, os
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "a.wav"; write_wav(p, noisy_speech(1.0))
            back = read_wav(p); self.assertEqual(back.sample_rate, SR); self.assertEqual(back.channels, 1)

class TestDSP(unittest.TestCase):
    def test_denoise_improves_snr(self):
        src = noisy_speech(); out = dsp.denoise(src, 1.0)
        self.assertGreater(analyse(out)["snr_db_est"], analyse(src)["snr_db_est"] + 3)
    def test_strength_zero_is_identity(self):
        src = noisy_speech(1.0)
        self.assertTrue(np.allclose(dsp.denoise(src, 0.0).samples, src.samples))
    def test_strength_blend_between(self):
        src = noisy_speech(); half = analyse(dsp.denoise(src, 0.5))["snr_db_est"]
        self.assertGreater(half, analyse(src)["snr_db_est"])
    def test_limiter_ceiling(self):
        loud = Audio((np.sin(np.arange(SR)/SR*2*np.pi*440)*2).astype(np.float32).reshape(-1,1), SR)
        self.assertLessEqual(float(np.max(np.abs(dsp.limit(loud, -1.0).samples))), 10**(-1/20)+1e-6)
    def test_rumble_removed(self):
        t = np.arange(SR*2)/SR
        x = Audio((0.5*np.sin(2*np.pi*30*t)).astype(np.float32).reshape(-1,1), SR)
        y = dsp.remove_dc_and_rumble(x.samples, SR, 70)
        self.assertLess(float(np.sqrt(np.mean(y**2))), 0.2)

class TestPipeline(unittest.TestCase):
    def test_youtube_preset_hits_target(self):
        r = clean(noisy_speech(level=0.08), CleanConfig(preset="youtube", strength=0.8))
        self.assertAlmostEqual(r.after["loudness_lufs_est"], -14.0, delta=1.5)
        self.assertLessEqual(r.after["peak_dbfs"], -0.9)
        self.assertGreater(r.after["snr_db_est"], r.before["snr_db_est"])
    def test_podcast_preset_quieter_than_youtube(self):
        src = noisy_speech(level=0.08)
        yt = clean(src, CleanConfig(preset="youtube")).after["loudness_lufs_est"]
        pod = clean(src, CleanConfig(preset="podcast")).after["loudness_lufs_est"]
        self.assertLess(pod, yt)
    def test_unknown_preset_rejected(self):
        with self.assertRaises(ValueError): clean(noisy_speech(1.0), CleanConfig(preset="mars"))
    def test_deepfilternet_fallback_is_honest(self):
        r = clean(noisy_speech(2.0), CleanConfig(backend="deepfilternet"))
        if r.backend_used != "deepfilternet":
            self.assertTrue(any("not found" in w for w in r.warnings))
    def test_report_renders(self):
        r = clean(noisy_speech(2.0), CleanConfig())
        md = report_markdown(r, CleanConfig())
        self.assertIn("Before", md); self.assertIn("estimate", md)
    def test_cli_clean_and_analyse(self):
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            src, dst = Path(td)/"in.wav", Path(td)/"out.wav"; write_wav(src, noisy_speech(2.0))
            self.assertEqual(cli_main(["analyse", str(src)]), 0)
            self.assertEqual(cli_main(["clean", str(src), "-o", str(dst), "--preset", "podcast"]), 0)
            self.assertTrue(dst.exists() and dst.stat().st_size > 1000)

if __name__ == "__main__":
    unittest.main()
