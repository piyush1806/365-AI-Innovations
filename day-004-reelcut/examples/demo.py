"""Offline demo: plan the Hinglish sample, and (if ffmpeg exists) render it.

Run:  PYTHONPATH=src python examples/demo.py
No API keys, no model download, no network.
"""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from reelcut import EditConfig, demo_words, plan_edit, run  # noqa: E402


def main() -> int:
    words = demo_words()
    plan = plan_edit(words, source_duration=12.0)
    print(json.dumps(plan.summary(), indent=2, ensure_ascii=False))
    print("\ncaptions (output timeline):")
    for c in plan.captions:
        print(f"  [{c.start:5.2f}-{c.end:5.2f}] {c.text}")

    if not shutil.which("ffmpeg"):
        print("\nffmpeg not found — plan only. Install FFmpeg to render.")
        return 0
    tmp = Path(tempfile.mkdtemp(prefix="reelcut-demo-"))
    src = tmp / "talk.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-f", "lavfi",
         "-i", "testsrc2=size=1280x720:rate=30:duration=12",
         "-f", "lavfi", "-i", "sine=frequency=440:duration=12",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
         "-shortest", str(src)], check=True, capture_output=True)
    out = tmp / "reel.mp4"
    result = run(src, out, words=words, config=EditConfig(), workdir=tmp)
    print(f"\nrendered synthetic reel: {result.output_path} "
          f"({result.plan.output_duration:.1f}s, 1080x1920)")
    print(f"captions: {result.ass_path}\nplan: {result.plan_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
