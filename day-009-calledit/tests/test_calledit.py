import csv, json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from calledit import Ledger, Prediction, Outcome, calibration_report
from calledit.ledger import LedgerError
from calledit.calibration import brier, auc, spearman, hook_similarity_score
from calledit.demo import run_demo
from calledit.cli import main as cli_main

def pred(vid, p=0.7, day=1, **kw):
    return Prediction(video_id=vid, title=vid, p_outperform=p,
                      created_at=f"2026-12-{day:02d}T00:00:00+00:00", **kw)

def out(vid, views, day=20):
    return Outcome(video_id=vid, views=views,
                   recorded_at=f"2026-12-{day:02d}T00:00:00+00:00")

class TestLedger(unittest.TestCase):
    def test_seal_detects_tampering(self):
        p = pred("a"); self.assertTrue(p.verify_seal())
        p.p_outperform = 0.99
        self.assertFalse(p.verify_seal())

    def test_duplicate_prediction_refused(self):
        led = Ledger(); led.register(pred("a"))
        with self.assertRaises(LedgerError): led.register(pred("a"))

    def test_outcome_before_prediction_refused(self):
        led = Ledger(); led.register(pred("a", day=10))
        with self.assertRaises(LedgerError): led.record_outcome(out("a", 100, day=5))

    def test_outcome_without_prediction_refused(self):
        with self.assertRaises(LedgerError): Ledger().record_outcome(out("ghost", 1))

    def test_duplicate_outcome_refused(self):
        led = Ledger(); led.register(pred("a")); led.record_outcome(out("a", 10))
        with self.assertRaises(LedgerError): led.record_outcome(out("a", 20))

    def test_baseline_uses_only_prior_posts_no_leakage(self):
        led = Ledger()
        for i, v in enumerate([100, 200, 300, 10000, 50]):
            led.register(pred(f"v{i}", day=i + 1)); led.record_outcome(out(f"v{i}", v))
        rows = led.joined()
        self.assertIsNone(rows[0]["outperformed"])          # <3 priors: unlabelled
        self.assertEqual(rows[3]["baseline_median_views"], 200)  # median(100,200,300)
        self.assertTrue(rows[3]["outperformed"])
        self.assertEqual(rows[4]["baseline_median_views"], 250)  # median incl. 10000
        self.assertFalse(rows[4]["outperformed"])

    def test_invalid_probability(self):
        with self.assertRaises(ValueError): pred("a", p=1.5)

    def test_csv_import_export_roundtrip(self):
        led = Ledger()
        for i in range(4): led.register(pred(f"v{i}", day=i + 1))
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, "in.csv")
            with open(src, "w", newline="") as fh:
                w = csv.writer(fh); w.writerow(["video_id", "views", "likes"])
                for i, v in enumerate([100, 200, 300, 900]): w.writerow([f"v{i}", v, 5])
            self.assertEqual(led.import_outcomes_csv(src), 4)
            dst = os.path.join(d, "out.csv")
            self.assertEqual(led.export_csv(dst), 4)
            self.assertIn("seal", open(dst).readline())

class TestCalibration(unittest.TestCase):
    def test_brier_perfect_and_worst(self):
        self.assertEqual(brier([(1.0, 1), (0.0, 0)]), 0.0)
        self.assertEqual(brier([(0.0, 1), (1.0, 0)]), 1.0)

    def test_auc(self):
        self.assertEqual(auc([(0.9, 1), (0.1, 0)]), 1.0)
        self.assertEqual(auc([(0.1, 1), (0.9, 0)]), 0.0)
        self.assertIsNone(auc([(0.5, 1)]))

    def test_spearman_monotonic_and_inverse(self):
        self.assertAlmostEqual(spearman([1, 2, 3, 4], [10, 20, 30, 40]), 1.0)
        self.assertAlmostEqual(spearman([1, 2, 3, 4], [40, 30, 20, 10]), -1.0)

    def test_demo_report_shape_and_signal_ranking(self):
        result = run_demo(Ledger())
        rep = result["report"]
        self.assertEqual(rep["n_scored"], 9)  # 12 posts, first 3 unlabelled
        self.assertIsNotNone(rep["brier"]); self.assertIsNotNone(rep["auc"])
        trust = {t["feature"]: t for t in rep["feature_trust"]}
        # synthetic ground truth: hook_score drives views, thumb_score is noise
        self.assertGreater(trust["hook_score"]["spearman_rho"], 0.7)
        self.assertGreater(abs(trust["hook_score"]["trust"]),
                           abs(trust["thumb_score"]["trust"]))
        self.assertIn("SYNTHETIC", result["note"])

    def test_small_sample_warning(self):
        led = Ledger()
        for i, v in enumerate([100, 200, 300, 900]):
            led.register(pred(f"v{i}", day=i + 1)); led.record_outcome(out(f"v{i}", v))
        rep = calibration_report(led.joined())
        self.assertTrue(any("only 1 scored" in w for w in rep["warnings"]))

    def test_hook_similarity_prefers_winner_language(self):
        led = Ledger(); run_demo(led)
        score = hook_similarity_score("boss ne bola weekend bhi kaam hai", led.joined())
        self.assertIsNotNone(score["score"])
        self.assertIn("boss", score["nearest"][0]["hook"])

    def test_hook_similarity_empty(self):
        self.assertIsNone(hook_similarity_score("anything", [])["score"])

class TestCli(unittest.TestCase):
    def test_demo_cli(self):
        self.assertEqual(cli_main(["demo"]), 0)

    def test_call_outcome_report_flow(self):
        with tempfile.TemporaryDirectory() as d:
            db = os.path.join(d, "t.db")
            self.assertEqual(cli_main(["--db", db, "call", "v1", "Title",
                                       "--p", "0.8", "--features", "hook_score=90"]), 0)
            self.assertEqual(cli_main(["--db", db, "outcome", "v1", "5000"]), 0)
            self.assertEqual(cli_main(["--db", db, "report"]), 0)
            # duplicate call must fail cleanly
            self.assertEqual(cli_main(["--db", db, "call", "v1", "Again"]), 1)

if __name__ == "__main__":
    unittest.main()
