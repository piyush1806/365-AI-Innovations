# ClearTake architecture

## Problem / users
Creators (reels, podcasts, talking-head video) record in noisy rooms, then either upload voice data to a metered cloud enhancer or ship quiet, hissy audio that platforms turn up (noise included). Users: solo creators, podcasters, anyone batch-cleaning recordings locally.

## Existing limits
Adobe free: audio-only, 30 min/file, 1 h/day, fixed strength, upload. Paid: $19.99/mo Firefly Pro bundle. OSS denoisers (DeepFilterNet, Resemble Enhance, CrispVoice): denoise only — no diagnosis, no loudness targeting, no video remux, no batch A/B report.

## Unique value
One local pass: diagnose → strength-blended cleanup → platform loudness → report, for audio **and** video, in batch, with an optional neural backend hook instead of a hard dependency.

## Data flow
`file → (ffmpeg extract if video/non-WAV) → analyse → DC/rumble HP → denoise (spectral | DeepFilterNet) blended by strength → compress → loudness normalise to preset → peak limit → analyse → (ffmpeg remux, video stream copy) → report`

## Stack justification
Python + numpy only for the core (FFT/STFT via numpy; WAV via stdlib) so it installs anywhere with no keys/GPU. FFmpeg only at the container edge. FastAPI optional. No LLM needed — this is DSP; claiming AI where a Wiener filter suffices would be dishonest. The neural path is an explicit optional backend.

## Security / privacy / cost / scale
Fully offline; voice never leaves the machine (the privacy point vs cloud enhancers). No credentials anywhere. Cost = local CPU. Scale = batch directory mode; stateless per file, trivially parallelisable. API has no auth — run it only on trusted networks (documented).

## Agentic workflow
Deterministic pipeline with a diagnosis stage whose `issues` list is machine-readable — an agent (e.g. ReelCut, Day 4) can decide strength/preset from the diagnosis and verify the after-report, rather than blindly processing.
