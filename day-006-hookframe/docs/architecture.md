# HookFrame architecture

## Problem / users
Creators (especially Hindi/Hinglish talking-head and tutorial channels) need
3 testable thumbnails per video. Paid generators meter credits and synthesise
faces; free grabbers need manual frame hunting and give no quality signal.

## Gap (researched 2026-12-28)
- vidIQ: free 150 credits/mo, a thumbnail costs 22 (~6/mo), Boost US$19/mo or
  $199/yr; Pikzels Essential $27/mo annual; Thumbnail.ai from $9/mo
  (vendor pages read Nov–Dec 2026 via OpusClip/NeuralMinute roundups).
- OSS: manual frame extractors (ThumbGen, ThumbCraft — seek-and-save) and a
  heavy face-consistent AI generator (jordicor, local image models). Neither
  chains frame scoring + transcript hooks + title-duplication + badge/readability
  audit in one local, key-free tool.
- Platform shift: YouTube now recommends 3840×2160 / 50MB (was 1280×720/2MB),
  custom Shorts thumbnails exist, and A/B tests downscale *all* variants if any
  is below 1280×720 (YouTube Help via Dec 2026 checks). HookFrame encodes the
  floor and badge zone so variants stay test-valid.

## Data flow
video ─FFmpeg fps sample→ frames ─score/reject/diversify→ top-3 frames
transcript+title ─mine/rank/dedupe→ hooks (title-overlap penalised)
frame+hook ─render (calm-side layout, accent, scrim)→ variants + 9:16 cover
variant ─audit (160px readability, badge, contrast, overlap)→ manifest.json

## Modules
- `frames.py` extraction + deterministic scoring (edge sharpness, exposure,
  contrast, saturation, per-region calmness for text placement)
- `hooks.py` cue lexicons (EN + Hinglish), window mining, diversity rules
- `render.py` Pillow composition, font fitting, badge-safe geometry
- `audit.py` pre-upload checks and 0–100 score
- `pipeline.py` / `cli.py` / `api.py` orchestration; FastAPI optional

## Design choices
- **Deterministic core, LLM optional**: hooks must work offline with no key;
  an LLM rewriter can only re-rank, never invent claims (numbers come from
  the transcript verbatim).
- **No face recognition**: privacy and simplicity; expression scoring is a
  roadmap item using a local model, not an upload.
- **Security/privacy**: everything local; no network calls in core; paths are
  user-supplied; no credentials anywhere (`.env.example` names only).
- **Cost/scalability**: CPU-only, seconds per video; batch = loop the CLI.
  Frame sampling caps at 60 frames regardless of video length.

## Roadmap
Local face/eye-open scoring, background blur/gradient styles, brand kit
(colours/logo), 3840×2160 render option, ReelCut/ClearTake chain
(clean → cut → caption → thumbnail in one command), CTR log import to learn
which hook cues win per channel.
