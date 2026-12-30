import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from safepost import Draft, MaterialConnection, Segment, audit
from safepost.cli import DEMO, draft_from_dict, main
from safepost.disclosure import find_labels, required_overlay_seconds


def rules(result):
    return [f.rule_id for f in result.findings]


class Disclosure(unittest.TestCase):
    def test_genuine_purchase_needs_no_label(self):
        r = audit(Draft(caption="Loved this cafe I paid for myself"))
        self.assertNotIn("DISC-MISSING", rules(r))

    def test_free_product_needs_label_even_honest_review(self):
        r = audit(Draft(caption="Honest review, brand sent it free",
                        material_connection=MaterialConnection.FREE_PRODUCT))
        self.assertIn("DISC-MISSING", rules(r))
        self.assertTrue(r.corrected_caption.startswith("#FreeGift"))

    def test_collab_is_invalid_label(self):
        r = audit(Draft(caption="New drop #collab",
                        material_connection=MaterialConnection.PAID))
        self.assertIn("DISC-INVALID-LABEL", rules(r))
        self.assertTrue(r.corrected_caption.startswith("#Ad"))
        self.assertNotIn("#collab", r.corrected_caption)

    def test_buried_label_flagged(self):
        cap = "x" * 120 + " #Ad"
        r = audit(Draft(caption=cap, material_connection=MaterialConnection.PAID))
        self.assertIn("DISC-BURIED", rules(r))

    def test_upfront_label_passes_and_caption_unchanged(self):
        cap = "#Ad Trying the new shoes today"
        r = audit(Draft(caption=cap, material_connection=MaterialConnection.PAID))
        self.assertNotIn("DISC-BURIED", rules(r))
        self.assertNotIn("DISC-MISSING", rules(r))
        self.assertEqual(r.corrected_caption, cap)

    def test_adventure_is_not_ad_label(self):
        self.assertEqual(find_labels("my adventure begins"), [])

    def test_platform_tag_alone_warns(self):
        r = audit(Draft(caption="New launch!", platform_paid_label=True,
                        material_connection=MaterialConnection.PAID))
        self.assertIn("DISC-PLATFORM-ONLY", rules(r))

    def test_overlay_duration_bands(self):
        self.assertEqual(required_overlay_seconds(10), 3.0)
        self.assertEqual(required_overlay_seconds(15), 3.0)
        self.assertEqual(required_overlay_seconds(45), 15.0)
        self.assertEqual(required_overlay_seconds(300, brand_span_s=40), 40.0)

    def test_short_overlay_blocker(self):
        r = audit(Draft(caption="#Ad review", duration_s=45,
                        on_screen_label_seconds=2,
                        material_connection=MaterialConnection.PAID))
        self.assertIn("DISC-OVERLAY-SHORT", rules(r))
        self.assertEqual(r.disclosure_plan["required_on_screen_seconds"], 15.0)


class Claims(unittest.TestCase):
    def test_guaranteed_returns_blocker(self):
        r = audit(Draft(caption="Guaranteed returns, join now", category="finance"))
        self.assertIn("CLAIM-FIN-GUARANTEED", rules(r))

    def test_negated_guarantee_not_flagged(self):
        r = audit(Draft(caption="Returns are not guaranteed, market risk hai"))
        self.assertNotIn("CLAIM-FIN-GUARANTEED", rules(r))

    def test_double_your_money(self):
        r = audit(Draft(caption="Double your money in 30 days"))
        self.assertIn("CLAIM-FIN-RETURNS", rules(r))

    def test_cure_claim_and_negation(self):
        bad = audit(Draft(caption="This cures diabetes in a week"))
        self.assertIn("CLAIM-HEALTH-CURE", rules(bad))
        ok = audit(Draft(caption="This does not cure diabetes, see a doctor"))
        self.assertNotIn("CLAIM-HEALTH-CURE", rules(ok))

    def test_absolute_and_weight(self):
        r = audit(Draft(caption="100% safe, lose 10 kg fast"))
        self.assertIn("CLAIM-ABSOLUTE", rules(r))
        self.assertIn("CLAIM-HEALTH-WEIGHT", rules(r))

    def test_finance_qualification_warning_and_disclaimer(self):
        r = audit(Draft(caption="Buy this stock now", category="finance"))
        self.assertIn("CAT-FINANCE-QUAL", rules(r))
        ok = audit(Draft(caption="Education only, not financial advice",
                         category="finance"))
        self.assertNotIn("CAT-FINANCE-QUAL", rules(ok))


class LanguagePrivacy(unittest.TestCase):
    def test_hinglish_profanity_bleep_range(self):
        r = audit(Draft(segments=[Segment(3, 5, "yeh chutiya plan hai")]))
        self.assertIn("LANG-PROFANITY", rules(r))
        self.assertEqual(r.bleep_ranges[0]["start"], 3)

    def test_masked_profanity(self):
        r = audit(Draft(caption="what the f*ck is this"))
        self.assertIn("LANG-PROFANITY", rules(r))

    def test_phone_number_blocker_and_redacted(self):
        r = audit(Draft(caption="call me 9876543210"))
        f = [x for x in r.findings if x.rule_id == "PRIV-PERSONAL-DATA"][0]
        self.assertNotIn("9876543210", f.evidence)

    def test_upi_id_flagged(self):
        r = audit(Draft(caption="pay at shop@okhdfcbank please"))
        self.assertIn("PRIV-PERSONAL-DATA", rules(r))


class ScoringAndDemo(unittest.TestCase):
    def test_clean_draft_publishes_100(self):
        r = audit(Draft(caption="#Ad Trying these shoes, comfy so far",
                        duration_s=30, on_screen_label_seconds=10,
                        material_connection=MaterialConnection.PAID))
        self.assertEqual((r.score, r.verdict), (100, "publish"))

    def test_demo_draft_holds_with_expected_findings(self):
        r = audit(draft_from_dict(DEMO))
        for expected in ("DISC-INVALID-LABEL", "DISC-OVERLAY-SHORT",
                         "CLAIM-ABSOLUTE", "PRIV-PERSONAL-DATA"):
            self.assertIn(expected, rules(r))
        self.assertIn(r.verdict, ("fix_first", "hold"))
        self.assertLess(r.score, 60)

    def test_repeated_profanity_capped_deduction(self):
        segs = [Segment(i, i + 1, "fuck") for i in range(10)]
        r = audit(Draft(segments=segs))
        self.assertGreaterEqual(r.score, 60)  # per-rule cap, not zeroed

    def test_cli_demo_exit_code(self):
        self.assertEqual(main(["demo"]), 1)  # findings -> non-zero for CI

    def test_bad_segment_rejected(self):
        with self.assertRaises(ValueError):
            Segment(5, 2, "backwards")


if __name__ == "__main__":
    unittest.main()
