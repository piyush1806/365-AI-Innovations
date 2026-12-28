import json, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from PIL import Image, ImageDraw, ImageFilter
from hookframe.audit import audit_variant
from hookframe.frames import rank_frames, score_frame
from hookframe.hooks import extract_hooks, title_overlap
from hookframe.pipeline import build
from hookframe.render import render_variant

TRANSCRIPT = ("Most people make one galti with AI agents. "
              "I saved 40000 rupees by removing 3 paid tools. "
              "Nobody tells you this secret about captions. "
              "Ye galti mat karna, paisa waste hoga.")


def make_frame(path, busy_left=False, blur=False, dark=False):
    img = Image.new("RGB", (1280, 720), (20, 20, 30) if dark else (70, 110, 170))
    d = ImageDraw.Draw(img)
    x0 = 60 if busy_left else 760
    for i in range(14):  # detailed "subject" block on one side
        d.ellipse([x0 + i * 22, 140 + (i % 5) * 90, x0 + i * 22 + 120, 300 + (i % 5) * 90],
                  fill=(230, 170, 60) if i % 2 else (200, 70, 60), outline=(255, 255, 255))
    if blur:
        img = img.filter(ImageFilter.GaussianBlur(9))
    img.save(path)
    return path


class Hooks(unittest.TestCase):
    def test_number_and_hinglish_hooks_rank(self):
        hooks = extract_hooks(TRANSCRIPT, title="My AI Agent Setup")
        texts = " | ".join(h.text for h in hooks)
        self.assertTrue(any(any(c.isdigit() for c in h.text) for h in hooks), texts)
        self.assertTrue(hooks[0].score >= hooks[-1].score)

    def test_title_overlap_penalised(self):
        self.assertEqual(title_overlap("AI AGENT SETUP", "My AI Agent Setup"), 1.0)
        self.assertEqual(title_overlap("40000 RUPEES SAVED", "My AI Agent Setup"), 0.0)
        hooks = extract_hooks("AI agent setup is here. I saved 40000 rupees today.",
                              title="AI Agent Setup")
        self.assertIn("40,000", hooks[0].text)

    def test_no_transcript_fallback(self):
        with tempfile.TemporaryDirectory() as td:
            img = make_frame(Path(td) / "a.jpg")
            m = build(images=[img], title="Agent Budget Guide", out_dir=Path(td) / "out")
            self.assertEqual(len(m["variants"]), 3)
            self.assertFalse(m["synthetic_face"])


class Frames(unittest.TestCase):
    def test_sharp_beats_blur_and_dark_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            sharp = score_frame(make_frame(td / "s.jpg"))
            blur = score_frame(make_frame(td / "b.jpg", blur=True))
            Image.new("RGB", (1280, 720), (8, 8, 10)).save(td / "d.jpg")
            dark = score_frame(td / "d.jpg")
            self.assertGreater(sharp.score, blur.score)
            self.assertIsNotNone(dark.rejected)

    def test_text_space_is_calm_side(self):
        with tempfile.TemporaryDirectory() as td:
            f = score_frame(make_frame(Path(td) / "a.jpg", busy_left=False))
            self.assertEqual(f.text_space_side, "left")

    def test_temporal_diversity(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            cands = [(make_frame(td / f"{i}.jpg"), float(i)) for i in range(6)]
            picked = rank_frames(cands, top=2, min_gap_seconds=3.0)
            ts = [p.timestamp for p in picked]
            self.assertTrue(all(abs(a - b) >= 3 for a in ts for b in ts if a != b))


class RenderAudit(unittest.TestCase):
    def test_variant_dimensions_badge_safe_readable(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            frame = make_frame(td / "f.jpg")
            out = td / "thumb.jpg"
            layout = render_variant(frame, "40000 RUPEES SAVED", out, side="left")
            self.assertEqual((layout["width"], layout["height"]), (1920, 1080))
            self.assertTrue(layout["timestamp_safe"])
            self.assertEqual(layout["accent_word"], "40000")
            a = audit_variant(out, "40000 RUPEES SAVED", "My Agent Setup", layout)
            self.assertTrue(a.readable_at_160px)
            self.assertEqual(a.title_overlap, 0.0)
            self.assertGreater(a.score, 80)

    def test_long_hook_warned(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            frame = make_frame(td / "f.jpg")
            hook = "THIS IS A VERY LONG HOOK TEXT HERE"
            layout = render_variant(frame, hook, td / "t.jpg", side="left")
            a = audit_variant(td / "t.jpg", hook, "", layout)
            self.assertTrue(any("words" in w for w in a.warnings))


class Pipeline(unittest.TestCase):
    def test_images_end_to_end_manifest(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            imgs = [make_frame(td / f"{i}.jpg", busy_left=bool(i % 2)) for i in range(3)]
            m = build(images=imgs, transcript=TRANSCRIPT, title="My AI Agent Setup",
                      out_dir=td / "out")
            self.assertEqual(len(m["variants"]), 3)
            self.assertIsNotNone(m["vertical_cover"])
            self.assertEqual(m["vertical_cover"]["audit"]["width"], 1080)
            manifest = json.loads((td / "out" / "manifest.json").read_text())
            self.assertEqual(manifest["variants"][0]["audit"]["width"], 1920)

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg required")
    def test_real_video_end_to_end(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            video = td / "clip.mp4"
            subprocess.run(["ffmpeg", "-y", "-v", "error",
                            "-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=10:duration=8",
                            "-c:v", "libx264", "-pix_fmt", "yuv420p", str(video)],
                           check=True, capture_output=True)
            m = build(video=video, transcript=TRANSCRIPT, title="Agent Setup",
                      out_dir=td / "out")
            self.assertEqual(len(m["variants"]), 3)
            self.assertTrue(all(v["frame"]["timestamp"] is not None
                                for v in m["variants"]))


if __name__ == "__main__":
    unittest.main()
