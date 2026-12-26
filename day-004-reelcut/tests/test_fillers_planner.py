import unittest

from reelcut.fillers import detect_fillers, normalise, script_of
from reelcut.models import EditConfig, Word
from reelcut.planner import chunk_captions, plan_edit, remap_words
from reelcut.transcribe import demo_words


def W(text, s, e, c=0.95):
    return Word(text, s, e, c)


class TestFillers(unittest.TestCase):
    def test_safe_fillers_cut(self):
        kept, removed = detect_fillers(
            [W("Um,", 0, .3), W("hello", .4, .8), W("uh", .9, 1.1), W("world", 1.2, 1.6)])
        self.assertEqual([w.text for w in kept], ["hello", "world"])
        self.assertEqual(len(removed), 2)

    def test_meaningful_like_kept_by_default(self):
        kept, _ = detect_fillers([W("I", 0, .2), W("like", .2, .5), W("it", .5, .7)])
        self.assertEqual(len(kept), 3)

    def test_aggressive_cuts_like_and_matlab(self):
        kept, removed = detect_fillers(
            [W("matlab", 0, .4), W("like", .5, .8), W("agents", .9, 1.3)],
            aggressive=True)
        self.assertEqual([w.text for w in kept], ["agents"])
        self.assertEqual(len(removed), 2)

    def test_phrase_you_know(self):
        kept, removed = detect_fillers(
            [W("you", 0, .2), W("know", .2, .5), W("agents", .6, 1.0)])
        self.assertEqual([w.text for w in kept], ["agents"])
        self.assertEqual(len(removed), 2)

    def test_hindi_devanagari_filler(self):
        kept, _ = detect_fillers([W("हम्म", 0, .4), W("आज", .5, .8), W("हम", .8, 1.0)])
        self.assertEqual([w.text for w in kept], ["आज", "हम"])

    def test_stutter_repeat(self):
        kept, removed = detect_fillers(
            [W("the", 0, .2), W("the", .25, .45), W("tool", .5, .8)])
        self.assertEqual([w.text for w in kept], ["the", "tool"])
        self.assertEqual(len(removed), 1)

    def test_repeat_far_apart_kept(self):
        kept, _ = detect_fillers([W("very", 0, .3), W("very", 2.0, 2.3)])
        self.assertEqual(len(kept), 2)

    def test_normalise_and_script(self):
        self.assertEqual(normalise("Um,"), "um")
        self.assertEqual(script_of("आज"), "devanagari")
        self.assertEqual(script_of("hello"), "latin")
        self.assertEqual(script_of("AI एजेंट"), "mixed")


class TestPlanner(unittest.TestCase):
    def test_demo_plan_cuts_fillers_and_pause(self):
        plan = plan_edit(demo_words(), source_duration=12.0)
        texts = [w.text for w in plan.removed_fillers]
        self.assertIn("Um,", texts)
        self.assertIn("Uh", texts)
        self.assertLess(plan.output_duration, 12.0)
        self.assertGreater(plan.removed_seconds, 1.5)  # two long pauses + fillers

    def test_matlab_kept_default_cut_aggressive(self):
        words = demo_words()
        self.assertIn("Matlab", [w.text for w in plan_edit(words, 12.0).kept_words])
        agg = plan_edit(words, 12.0, EditConfig(aggressive_fillers=True))
        self.assertNotIn("Matlab", [w.text for w in agg.kept_words])

    def test_output_words_monotonic_and_within_duration(self):
        plan = plan_edit(demo_words(), source_duration=12.0)
        starts = [w.start for w in plan.output_words]
        self.assertEqual(starts, sorted(starts))
        self.assertLessEqual(plan.output_words[-1].end,
                             plan.output_duration + 0.01)
        self.assertGreaterEqual(plan.output_words[0].start, 0.0)

    def test_remap_shifts_after_cut(self):
        # 1s speech, 3s silence, 1s speech -> second word near ~1.2s out.
        words = [W("hello", 0.0, 1.0), W("world", 4.0, 5.0)]
        plan = plan_edit(words, source_duration=5.0)
        self.assertEqual(len(plan.keep_ranges), 2)
        self.assertAlmostEqual(plan.output_words[1].start, 1.17, delta=0.15)

    def test_short_pause_not_cut(self):
        words = [W("hello", 0.0, 0.5), W("world", 0.8, 1.3)]  # 0.3s gap
        plan = plan_edit(words, source_duration=1.3)
        self.assertEqual(len(plan.keep_ranges), 1)

    def test_keep_fillers_config(self):
        plan = plan_edit(demo_words(), 12.0, EditConfig(remove_fillers=False))
        self.assertEqual(plan.removed_fillers, [])

    def test_empty_and_all_filler_rejected(self):
        with self.assertRaises(ValueError):
            plan_edit([], source_duration=1.0)
        with self.assertRaises(ValueError):
            plan_edit([W("um", 0, .3), W("uh", .4, .6)], source_duration=1.0)

    def test_low_confidence_warning(self):
        plan = plan_edit([W("hello", 0, .5, 0.3), W("world", .6, 1.0, 0.9)],
                         source_duration=1.0)
        self.assertTrue(any("confidence" in w for w in plan.warnings))

    def test_caption_chunking_caps_and_sentence_break(self):
        words = [W(f"w{i}", i * 0.3, i * 0.3 + 0.25) for i in range(9)]
        chunks = chunk_captions(words, EditConfig(max_words_per_caption=4))
        self.assertTrue(all(len(c.words) <= 4 for c in chunks))
        words2 = [W("done.", 0, .4), W("next", .5, .8)]
        self.assertEqual(len(chunk_captions(words2, EditConfig())), 2)

    def test_config_validation(self):
        with self.assertRaises(ValueError):
            EditConfig(caption_style="neon")
        with self.assertRaises(ValueError):
            EditConfig(keep_pause=1.0, max_pause=0.4)
        with self.assertRaises(ValueError):
            EditConfig(width=1079)

    def test_remap_direct(self):
        from reelcut.models import KeepRange
        out = remap_words([W("a", 0, 1), W("b", 5, 6)],
                          [KeepRange(0, 1), KeepRange(5, 6)])
        self.assertEqual([(w.text, w.start) for w in out], [("a", 0.0), ("b", 1.0)])


if __name__ == "__main__":
    unittest.main()
