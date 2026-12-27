# ClearTake — local voice cleanup + platform loudness

Day 5 of [365 AI Innovations](https://github.com/piyush1806/365-AI-Innovations). A free, local alternative to Adobe Podcast Enhance Speech / Cleanvoice-style cleanup — built for the gap those tools leave, not as a clone.

## The gap (researched 2026-12-27)
- **Adobe Podcast Enhance Speech** free tier: audio only, one file at a time, ≤30 min / 500 MB, 1 hour/day, **no strength control**, upload required. Video, batch and the strength slider need Firefly Pro at **US$19.99/mo** (standalone Podcast Premium was discontinued 2026-08-30). Sources checked Dec 2026: podcaststudio.com alternatives roundup (updated 2026-12-17), stork.ai and devmixa reviews of Adobe's pricing pages.
- **Open-source denoisers exist but stop at denoising**: DeepFilterNet (MIT/Apache-2.0, last release v0.5.6, Aug 2023), Resemble Enhance (MIT, PyPI 0.0.1 Dec 2023, pinned old PyTorch), CrispVoice (MIT, Dec 2026). None chains *video-in → diagnosis → strength-blended cleanup → platform loudness target → A/B report* in one local pass.
- OpusClip-style long→shorts was rejected for today: already crowded free (AutoClip ~21k stars MIT, SupoClip, Clipsmith, clipyyy — Dec 2026).

## What ClearTake does
```
cleartake clean talk.mp4 -o talk_clean.mp4 --preset youtube --strength 0.8
cleartake clean podcast.wav -o out.wav --preset podcast
cleartake batch ./recordings -o ./cleaned --preset reels
cleartake analyse interview.wav
```
1. **Diagnoses first** — SNR, noise floor, clipping, silence, DC offset, loudness, plain-English issues.
2. **Cleans** — rumble/DC high-pass → spectral (Wiener) denoise with a **strength blend knob** (0 = original, 1 = full; blending avoids robotic artefacts) → gentle compression. Optional DeepFilterNet backend if the `deep-filter` binary is installed (honest fallback + warning if not).
3. **Matches platform loudness** — YouTube/Reels/TikTok/Spotify −14 LUFS, podcast −16, broadcast −23, with a −1 dB peak ceiling.
4. **Video in, video out** — picture stream is copied untouched; only the voice track is replaced. Batch mode included. Nothing is uploaded; no credits, no watermark, no expiry.
5. **A/B report** — before/after SNR, noise floor, loudness, peak (Markdown/JSON).

## Install
```bash
pip install .            # core: numpy only
pip install ".[api]"     # + FastAPI server (uvicorn cleartake.api:app)
python examples/demo.py  # synthetic noisy voice -> cleaned, prints A/B report
```
FFmpeg is needed only for non-WAV audio and video files.

## Honest limits
- Loudness is a **gated-RMS estimate**, not a certified BS.1770 meter (expect ~±1 LU on speech).
- Spectral denoise assumes some pauses to learn the noise profile; constant music/overlap will fool it. It will not match Adobe's generative resynthesis on badly damaged audio — use `--backend deepfilternet` for a neural pass.
- Peak ceiling is sample-peak, not oversampled true-peak.
- Compressor/high-pass loops are Python-speed: fine for creator-length files, not a real-time plugin.

## Tests
`python -m unittest discover -s tests` — 14 tests (analysis, denoise SNR gain, blend identity, limiter, presets, CLI, honest backend fallback). Demo verified end-to-end including a real MP4 remux via FFmpeg.

MIT licence.
