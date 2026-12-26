import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from reelcut.captions import to_ass, to_srt
from reelcut.models import EditConfig, Word
from reelcut.pipeline import run
from reelcut.planner import plan_edit
from reelcut.render import build_command, build_filter, probe_duration, render
from reelcut.transcribe import demo_words, words_from_payload


class TestCaptions(unittest.TestCase):
    def setUp(self):
        self.plan = plan_edit(demo_words(), source_duration=12.0)

    def test_ass_structure_and_karaoke(self):
        ass = to_ass(self.plan.captions, style="bold")
        self.assertIn("[V4+ Styles]", ass)
        self.assertIn("PlayResX: 1080", ass)
        self.assertIn("\\k", ass)               # per-word highlight timing
        self.assertIn("Dialogue:", ass)
        self.assertIn("AAJ", ass)               # Latin upper-cased in bold

    def test_ass_presets_and_bad_style(self):
        for style in ("bold", "pop", "clean"):
            self.assertIn("Dialogue:", to_ass(self.plan.captions, style=style))
        clean = to_ass(self.plan.captions, style="clean")
        self.assertIn("aaj", clean)             # sentence case preserved
        with self.assertRaises(ValueError):
            to_ass(self.plan.captions, style="neon")

    def test_devanagari_not_uppercased_and_font_tagged(self):
        words = [Word("आज", 0, .4), Word("हम", .45, .7), Word("सीखेंगे।", .75, 1.2)]
        plan = plan_edit(words, source_duration=1.2)
        ass = to_ass(plan.captions, style="bold")
        self.assertIn("आज", ass)
        self.assertIn("Noto Sans Devanagari", ass)

    def test_ass_escaping(self):
        plan = plan_edit([Word("{hack}", 0, .5), Word("ok", .6, .9)],
                         source_duration=0.9)
        ass = to_ass(plan.captions)
        self.assertIn("\\{HACK\\}", ass)  # escaped + upper-cased (bold preset)

    def test_srt(self):
        srt = to_srt(self.plan.captions)
        self.assertIn("-->", srt)
        self.assertTrue(srt.startswith("1\n00:00:"))


class TestRenderCommand(unittest.TestCase):
    def test_filter_has_trim_concat_reframe_ass(self):
        plan = plan_edit(demo_words(), source_duration=12.0)
        f = build_filter(plan, "/tmp/caps.ass")
        self.assertIn("trim=start=", f)
        self.assertIn("concat=n=", f)
        self.assertIn("crop=1080:1920", f)
        self.assertIn("ass='/tmp/caps.ass'", f)
        self.assertIn("format=yuv420p", f)

    def test_blur_pad_and_loudnorm_and_none(self):
        plan = plan_edit(demo_words(), 12.0,
                         EditConfig(reframe="blur-pad", loudnorm=True))
        f = build_filter(plan)
        self.assertIn("boxblur", f)
        self.assertIn("loudnorm=I=-14", f)
        plan2 = plan_edit(demo_words(), 12.0, EditConfig(reframe="none"))
        self.assertNotIn("crop=", build_filter(plan2))

    def test_command_shape(self):
        plan = plan_edit(demo_words(), source_duration=12.0)
        cmd = build_command("in.mp4", "out.mp4", plan, "caps.ass")
        self.assertEqual(cmd[:3], ["ffmpeg", "-y", "-i"])
        self.assertIn("libx264", cmd)
        self.assertEqual(cmd[-1], "out.mp4")


class TestTranscriptPayloads(unittest.TestCase):
    def test_shapes(self):
        a = words_from_payload([{"word": " hi ", "start": 0, "end": .4,
                                 "probability": .9}])
        self.assertEqual(a[0].text, "hi")
        b = words_from_payload({"segments": [{"start": 0, "end": 1,
                                              "text": "hello world"}]})
        self.assertEqual(len(b), 2)
        self.assertLess(b[0].confidence, 0.5)  # evenly-spread = low conf
        with self.assertRaises(Exception):
            words_from_payload({"nope": 1})


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg not installed")
class TestEndToEndRender(unittest.TestCase):
    """Real render of a synthetic clip — proves the single-encode chain."""

    def test_render_synthetic_reel(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "src.mp4"
            subprocess.run(
                ["ffmpeg", "-y", "-f", "lavfi",
                 "-i", "testsrc2=size=1280x720:rate=30:duration=12",
                 "-f", "lavfi", "-i", "sine=frequency=440:duration=12",
                 "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                 "-shortest", str(src)],
                check=True, capture_output=True)
            out = Path(tmp) / "reel.mp4"
            result = run(src, out, words=demo_words(),
                         config=EditConfig(reframe="crop"), workdir=tmp)
            self.assertTrue(out.exists() and out.stat().st_size > 0)
            dur = probe_duration(out)
            self.assertAlmostEqual(dur, result.plan.output_duration, delta=0.6)
            self.assertLess(dur, 11.0)  # pauses/fillers really removed
            probe = subprocess.run(
                ["ffprobe", "-v", "error", "-select_streams", "v:0",
                 "-show_entries", "stream=width,height", "-of", "json",
                 str(out)], check=True, capture_output=True, text=True)
            stream = json.loads(probe.stdout)["streams"][0]
            self.assertEqual((stream["width"], stream["height"]), (1080, 1920))
            self.assertTrue(result.ass_path.exists())
            self.assertTrue(result.plan_path.exists())

    def test_render_missing_input(self):
        plan = plan_edit(demo_words(), source_duration=12.0)
        with self.assertRaises(Exception):
            render("/nonexistent/in.mp4", "/tmp/out.mp4", plan)


if __name__ == "__main__":
    unittest.main()
