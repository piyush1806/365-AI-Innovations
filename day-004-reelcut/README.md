# ReelCut

**Local-first talking-head reel editor.** One command turns a raw clip into a
finished vertical reel: filler + silence cut → animated word-by-word captions
burned in → 9:16 reframe. No uploads, no credits, no watermark.
Hindi / Hinglish aware.

Part of [365 AI Innovations](https://github.com/piyush1806/365-AI-Innovations)
— Day 4. MIT licensed.

## Why

The creator stack is metered and cloud-based (prices checked Dec 2026):
Descript from $16–24/mo (transcript editing, filler removal), Submagic from
$12–19/mo (animated captions, credit-metered), CapCut Pro ~$19.99/mo.
Free tools each do one step only: auto-editor cuts silence by loudness,
AutoCut edits by transcript checkboxes, WhisperX/faster-whisper only produce
word timestamps, Kdenlive/Shotcut need manual timeline work. **No single
open-source tool chained all three steps locally** — and none handle
Hinglish captions well. ReelCut is that chain.

Key design choices:

- **Plan before render.** The edit is an inspectable JSON plan (keep-ranges,
  removed fillers, captions) before FFmpeg touches a frame. `--dry-run`
  writes plan + ASS + SRT and renders nothing.
- **Exact caption remapping.** Word timestamps are remapped onto the cut
  timeline arithmetically, instead of re-transcribing the cut video
  (re-transcription after cutting measurably worsens word error).
- **Conservative filler cutting.** Only never-content sounds (um, uh, hmm,
  हम्म) are cut by default. Words that can carry meaning (like, basically,
  matlab, toh) need `--aggressive` — paid tools eat real words here.
- **Single encode.** Trim/concat/reframe/caption-burn happen in one
  FFmpeg `filter_complex`, so quality is not lost at every step.
- **Private by construction.** Transcription (faster-whisper) and rendering
  run on your machine. The optional HTTP API only plans from word JSON;
  it never receives footage.

## Install

Requires Python ≥3.10 and [FFmpeg](https://ffmpeg.org/download.html)
(with libass + libx264, standard in most builds) for rendering.

```bash
pip install -e .                 # core: zero dependencies
pip install -e '.[whisper]'      # + local faster-whisper transcription
pip install -e '.[api]'          # + FastAPI planning sidecar
```

## Use

```bash
# Full pipeline (transcribes locally with faster-whisper)
reelcut edit talk.mp4 -o reel.mp4 --language hinglish --style bold

# Bring your own word timestamps (WhisperX / whisper.cpp / any export)
reelcut edit talk.mp4 --transcript words.json -o reel.mp4

# Inspect the edit first — renders nothing
reelcut edit talk.mp4 --transcript words.json -o reel.mp4 --dry-run
reelcut plan words.json          # print the plan JSON
reelcut plan words.json --ass    # print animated ASS captions

# Offline demo (Hinglish sample, no model download)
reelcut demo
python examples/demo.py          # also renders a synthetic reel if ffmpeg exists
```

Options: `--style bold|pop|clean`, `--reframe crop|blur-pad|fit|none`,
`--max-pause 0.45 --keep-pause 0.18`, `--aggressive`, `--keep-fillers`,
`--loudnorm` (-14 LUFS), `--model tiny|base|small|medium|large-v3`,
`--no-burn` (sidecar captions only).

Every run writes `<output>.ass`, `<output>.srt` and `<output>.plan.json`
next to the reel, so captions can be restyled or re-rendered without
re-transcribing.

### Transcript JSON format

```json
{"words": [{"text": "aaj", "start": 0.70, "end": 0.95, "confidence": 0.95}]}
```

Also accepts a bare word list, faster-whisper/WhisperX segment shapes, and
segments without word timings (spread evenly, flagged low-confidence).

### Python API

```python
from reelcut import EditConfig, run

result = run("talk.mp4", "reel.mp4",
             config=EditConfig(language="hinglish", caption_style="pop"))
print(result.plan.summary())
```

### HTTP API (planning only)

```bash
uvicorn reelcut.api:app   # POST /plan {words, source_duration, config} -> plan+ASS+SRT
```

## Docker

```bash
docker build -t reelcut .
docker run --rm -v "$PWD:/work" reelcut edit /work/talk.mp4 \
  --transcript /work/words.json -o /work/reel.mp4
```

## How it works

```
media ──► faster-whisper (local, word timestamps) ──┐
       └─► or transcript JSON ──────────────────────┤
                                                    ▼
                              planner: filler/stutter cut,
                              pause tightening (breath kept),
                              timestamp remap, caption chunking
                                                    ▼
                              ASS karaoke captions (3 presets,
                              safe-zone margins, Devanagari font)
                                                    ▼
                              FFmpeg single encode: trim/concat,
                              9:16 crop|blur-pad|fit, burn-in,
                              optional loudnorm
```

Detail: [docs/architecture.md](docs/architecture.md).

## Tests

```bash
PYTHONPATH=src python -m unittest discover -s tests   # stdlib only
pip install -e '.[dev,api]' && python -m pytest -q    # + API tests
```

The end-to-end test renders a synthetic 12s clip with real FFmpeg and
asserts output duration and 1080×1920 dimensions.

## Honest limits (v0.1)

- Single speaker, talking-head framing. Reframe is centre-crop / blur-pad /
  fit — no face tracking yet, so off-centre speakers can be cropped badly.
- Caption quality = transcription quality. Hindi/Hinglish accuracy depends
  on Whisper model size (`small` minimum recommended; `medium`/`large-v3`
  better, slower). Low-confidence words are flagged in the plan.
- Filler/stutter detection is lexical, not semantic. Emphatic repeats
  ("very very good") with a short gap can be cut; `--keep-fillers` or
  editing the plan JSON is the escape hatch.
- No B-roll, zooms, hook titles, eye-contact or studio-sound — the paid
  tools still win there. See roadmap.
- ASS burn-in needs an FFmpeg build with libass; `--no-burn` + sidecar
  SRT/ASS works regardless. Devanagari rendering needs a Devanagari font
  (e.g. Noto Sans Devanagari) installed.

## Roadmap

Face-tracked reframe · hook-title + keyword emoji captions · bad-take /
retake detection · multi-speaker diarisation (WhisperX backend) ·
loudness two-pass · batch folder mode · Streamlit review UI over the plan
JSON (approve cuts before render).

## Licence

MIT. FFmpeg and faster-whisper keep their own licences.
