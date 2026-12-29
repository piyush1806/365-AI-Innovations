import json, sys, pathlib, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
from cliffcast.audit import audit, train, labelled, retention_at
from cliffcast.features import extract, FEATURES
from cliffcast.io import parse_srt, parse_retention_csv, load_history_bundle
from cliffcast.model import CliffModel, auc
from cliffcast.models import Segment
from cliffcast.synth import make_history, demo_draft
from cliffcast.cli import main

class TestIO(unittest.TestCase):
    def test_srt(self):
        segs = parse_srt("1\n00:00:00,000 --> 00:00:03,000\nyeh galti hai\n\n"
                         "2\n00:00:03,500 --> 00:00:06,000\ndekho kyun\n")
        self.assertEqual(len(segs), 2); self.assertEqual(segs[1].start, 3.5)
    def test_retention_percent_csv(self):
        pts = parse_retention_csv("time,retention\n0,100\n10,80\n20,60\n")
        self.assertEqual([p.pct for p in pts], [100, 80, 60])
    def test_retention_fraction_and_mmss(self):
        pts = parse_retention_csv("elapsed,audience\n0:00,1.0\n0:30,0.7\n1:00,0.5\n")
        self.assertEqual(pts[1].t, 30); self.assertAlmostEqual(pts[1].pct, 70)
    def test_retention_position_fraction_needs_duration(self):
        pts = parse_retention_csv("position,retention\n0,100\n0.5,70\n1,40\n", duration=60)
        self.assertEqual(pts[1].t, 30)
    def test_bad_csv_raises(self):
        with self.assertRaises(ValueError):
            parse_retention_csv("a,b\nx,y\n")
    def test_bundle_with_csv(self):
        bundle = json.dumps([{"video_id": "v1",
            "segments": [{"start": 0, "end": 5, "text": "hello world"}],
            "retention_csv": "time,retention\n0,100\n5,90\n"}])
        self.assertEqual(load_history_bundle(bundle)[0].video_id, "v1")

class TestFeatures(unittest.TestCase):
    def test_silence_and_filler(self):
        segs = [Segment(0, 3, "um matlab basically yeh hai"),
                Segment(5, 8, "sirf 3 steps, dekho kyun?")]
        f = extract(segs)
        self.assertGreater(f[0]["silence_ratio"], 0.5)
        self.assertGreater(f[0]["filler_rate"], f[1]["filler_rate"])
        self.assertEqual(f[1]["no_question"], 0.0)
        self.assertEqual(f[1]["no_number"], 0.0)
    def test_all_features_present(self):
        f = extract([Segment(0, 3, "hello")])[0]
        self.assertEqual(set(f), set(FEATURES))

class TestLearning(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.history = make_history()
        cls.model, cls.metrics = train(cls.history)
    def test_labels_relative(self):
        X, y, groups = labelled(self.history)
        self.assertEqual(len(X), 8 * 14)
        self.assertTrue(0 < sum(y) < len(y))
    def test_lovo_beats_chance_on_synthetic(self):
        # synthetic ground truth is strong; this checks the loop, not reality
        self.assertGreater(self.metrics["lovo_auc"], 0.75)
        self.assertEqual(self.metrics["lovo_n"], 8 * 14)
    def test_learns_sponsor_and_silence_punished(self):
        w = dict(zip(FEATURES, self.model.weights))
        self.assertGreater(w["sponsor"], 0)
        self.assertGreater(w["silence_ratio"], 0)
    def test_audit_ranks_sponsor_and_slow_above_hook(self):
        report = audit(demo_draft(), self.model)
        risks = [s["risk"] for s in report["segments"]]
        self.assertGreater(risks[3], risks[0])   # sponsor > hook
        self.assertGreater(risks[1], risks[4])   # slow filler > brisk hook
        self.assertTrue(report["calibrated"])
    def test_counterfactual_fix_reduces_risk(self):
        report = audit(demo_draft(), self.model)
        fixes = [f for s in report["segments"] for f in s["fixes"]]
        self.assertTrue(fixes)
        self.assertTrue(all(f["delta"] > 0.02 for f in fixes))
    def test_cold_start_is_labelled_uncalibrated(self):
        report = audit(demo_draft())
        self.assertFalse(report["calibrated"])
        self.assertIn("UNCALIBRATED", report["note"])
    def test_model_roundtrip(self):
        m2 = CliffModel.from_json(self.model.to_json())
        x = [0.1] * len(FEATURES)
        self.assertAlmostEqual(m2.predict(x), self.model.predict(x))
    def test_too_little_data_refused(self):
        with self.assertRaises(ValueError):
            CliffModel().fit([[0.0] * len(FEATURES)] * 5, [0, 1, 0, 1, 0])
    def test_retention_interpolation(self):
        h = self.history[0]
        mid = retention_at(h, h.retention[1].t)
        self.assertAlmostEqual(mid, h.retention[1].pct)
    def test_auc_perfect(self):
        self.assertEqual(auc([0.9, 0.1], [1, 0]), 1.0)

class TestCLI(unittest.TestCase):
    def test_demo_runs(self):
        self.assertEqual(main(["demo"]), 0)

if __name__ == "__main__":
    unittest.main()
