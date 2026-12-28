"""Demo: synthetic frames + transcript -> audited thumbnail variants.
Run: PYTHONPATH=src python examples/demo.py [out_dir]
For a real video: hookframe build clip.mp4 --transcript t.txt --title "..."
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from PIL import Image, ImageDraw
from hookframe.pipeline import build

out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("hookframe-demo-out")
out.mkdir(parents=True, exist_ok=True)
frames = []
for i, colour in enumerate([(70, 110, 170), (40, 140, 110), (150, 80, 140)]):
    img = Image.new("RGB", (1280, 720), colour)
    d = ImageDraw.Draw(img)
    for j in range(12):
        d.ellipse([760 + j * 24, 130 + (j % 5) * 95, 880 + j * 24, 290 + (j % 5) * 95],
                  fill=(240, 180, 70) if j % 2 else (210, 80, 60), outline=(255, 255, 255))
    p = out / f"demo-frame-{i}.jpg"; img.save(p); frames.append(p)

manifest = build(
    images=frames,
    transcript=("Most people make one galti with AI agents. "
                "I saved 40000 rupees by removing 3 paid tools. "
                "Nobody tells you this secret about captions."),
    title="My AI Agent Setup 2026", out_dir=out)
for v in manifest["variants"]:
    a = v["audit"]
    print(f"{v['file']}: {v['hook']['text']!r} audit={a['score']}/100 "
          f"readable@160px={a['readable_at_160px']} badge_safe={a['timestamp_safe']}")
print("cover:", manifest["vertical_cover"]["file"])
print("manifest:", out / "manifest.json")
