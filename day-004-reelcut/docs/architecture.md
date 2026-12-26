# ReelCut architecture

## Problem and users

Short-form creators (Reels/Shorts/TikTok), especially Hindi/Hinglish
talking-head creators, pay three metered cloud tools — transcript editor,
animated captions, vertical reframe — and upload unpublished footage to
all of them. Existing OSS covers each step in isolation; the chain, the
timestamp bookkeeping between steps, and Hinglish handling are missing.

## Design

Pipeline with a hard plan/render split:

1. **Transcribe** (`transcribe.py`) — faster-whisper locally with word
   timestamps (VAD off: silences are input to the cutter, not noise), or
   import word JSON from WhisperX/whisper.cpp/any exporter. Hinglish mode
   sets language=hi plus a romanised-Hindi initial prompt so Whisper does
   not force pure English or pure Devanagari spellings.
2. **Plan** (`fillers.py`, `planner.py`) — pure functions, zero deps:
   - Filler detection in two tiers: safe (um/uh/hmm/हम्म, phrases
     "you know"/"i mean", stutter repeats with ≤0.35s gap) and aggressive
     (like/basically/matlab/toh — off by default because they carry meaning).
   - Keep-ranges: speech plus 0.08s breath pad; pauses >0.45s tightened
     to ~0.18s so joins still breathe instead of machine-gun cutting.
   - **Timestamp remapping**: each kept word is mapped from source to
     output timeline by cumulative keep-range durations. This is the
     piece that makes cut+captions compose without re-transcription.
   - Caption chunking: ≤4 words, ≤28 chars, break on sentence end
     (including Devanagari danda ।) or >0.6s pause.
3. **Captions** (`captions.py`) — ASS with `\k` karaoke tags: libass
   animates the per-word highlight, no frame rendering code. Three
   presets (bold/pop/clean), 1080×1920 play-res, bottom margin 16% of
   height to clear Reels/Shorts UI, Latin upper-cased only in bold/pop,
   Devanagari words tagged with a Devanagari font. SRT sidecar too.
4. **Render** (`render.py`) — one FFmpeg `filter_complex`: trim/atrim per
   keep-range → concat → reframe (centre-crop / blur-pad / fit) → ASS
   burn-in → yuv420p; optional loudnorm to -14 LUFS. Single encode.
   Command construction is a pure function (unit-tested); execution is a
   thin subprocess wrapper with stderr-tail errors.
5. **Interfaces** — CLI (`edit`/`plan`/`demo`), Python API (`run()`),
   optional FastAPI sidecar (`POST /plan`). The API is planning-only by
   design: footage never transits HTTP.

## Stack justification

- **Python stdlib core**: planner/captions/render-command need no deps,
  so tests and plan inspection run anywhere; heavy pieces
  (faster-whisper, FastAPI) are optional extras.
- **faster-whisper (MIT) over WhisperX**: word timestamps without a
  diarisation token or GPU requirement; CTranslate2 int8 runs on CPU.
  WhisperX JSON still imports cleanly for users who need diarisation.
- **ASS/libass over programmatic rendering (Remotion/HyperFrames)**:
  captions are text animation, not a scene graph; libass does it in the
  same encode. Code-to-video is already covered free (HyperFrames,
  Apache 2.0) — ReelCut deliberately does not duplicate it.
- **FFmpeg** is the only system dependency; it is already free — the paid
  layer was always the workflow on top, which is what ReelCut provides.

## Security / privacy / cost

- No network calls in core; faster-whisper downloads model weights once
  from Hugging Face on first use, inference is local. No credentials,
  no telemetry, `.env.example` documents optional settings only.
- Transcript text is escaped before ASS emission (`{`, `}`, `\`) and
  filter paths are escaped for FFmpeg; subprocess uses argv lists, never
  shell strings.
- Cost: ₹0 marginal. CPU transcription of a 60s clip with `small` int8
  is roughly realtime-class on a modern laptop; render is one x264 pass.

## Scalability

Single-file, single-speaker v0.1. The plan JSON is the scaling seam:
batch mode = map `run()` over a folder; a review UI = edit plan JSON
between plan and render; face tracking = replace the crop filter
expression with a tracked crop window per keep-range. None of these
change the planner.

## Failure modes handled

Empty/all-filler transcripts refuse to plan (no silent empty reel);
low-confidence words surface as plan warnings; missing ffmpeg/ffprobe
and render failures raise with actionable messages; dry-run writes
plan+captions without rendering so a bad plan costs seconds, not an encode.
