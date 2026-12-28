# HookFrame

**Real-frame thumbnails with mined hooks and a pre-upload audit. No synthetic face, no upload, no credits.**

Paid AI thumbnail tools (vidIQ, Pikzels, Thumbnail.ai) generate a new image — often a face that was never in your video — and meter it in credits. Free frame-grabbers just extract a frame you pick by eye. HookFrame does the chain neither does locally:

1. **Scores your own frames** — sharpness, exposure, contrast, colour, and which side is calm enough for text; blur/black/transition frames are rejected, picks are temporally diverse.
2. **Mines hook text from your transcript** — numbers, stakes, curiosity and negation cues, Hindi/Hinglish included (`GALTI MAT KARNA` ranks, not just English clickbait), shortened to ≤4 words and **penalised for repeating your title** (thumbnail should complement, not duplicate).
3. **Renders 3 A/B variants** at 1920×1080 (above YouTube's 1280×720 test floor) plus a 1080×1920 vertical cover — text in the calm region, one accent word, scrim + stroke, never under the bottom-right duration badge.
4. **Audits before upload** — readable at 160px phone-feed size?, title overlap, badge safety, contrast, word count, dimensions, file size — with a score and warnings in `manifest.json`.

## Quick start

```bash
pip install .            # Pillow; FFmpeg on PATH for video input
hookframe build clip.mp4 --transcript transcript.txt --title "My AI Agent Setup 2026"
hookframe build --images frame1.jpg frame2.jpg --title "Agent Budget Guide"
hookframe hooks transcript.txt --title "My AI Agent Setup 2026"
PYTHONPATH=src python examples/demo.py   # synthetic demo, no video needed
```

Output: `hookframe-out/thumbnail-{A,B,C}.jpg`, `cover-9x16.jpg`, source frames, and `manifest.json` explaining every pick (frame score, hook reasons, audit).

## Why real frames?

A generated face/expression that never appears in the video is a trust and platform-policy risk, and it ages badly. HookFrame's manifest states `synthetic_face: false` — what viewers click is what they get. The trade-off is honest: it cannot invent a shocked expression you never made.

## Limits (v0.1)

- No face/expression detection yet — frame scoring is image-quality + text-space, so check the 3 picks; roadmap adds optional local face/eye scoring.
- Hook mining is deterministic (no LLM required); an optional rewriter hook is stubbed via `HOOKFRAME_LLM_URL`.
- 1920×1080, not YouTube's newer 3840×2160 recommendation — upscaling a 1080p frame adds no detail; render size is one parameter.
- Font: set `HOOKFRAME_FONT` to a bold Devanagari TTF for Hindi-script hooks.

## Develop

```bash
PYTHONPATH=src python -m unittest discover -s tests   # 10 tests
docker compose run --rm hookframe hooks examples/transcript.txt
```

Optional FastAPI surface (`pip install .[api]`): `GET /health`, `POST /hooks`.

MIT licensed. Day 6 of the 365 AI Innovations series.
