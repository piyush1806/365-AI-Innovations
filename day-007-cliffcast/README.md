# CliffCast — learn your own retention cliffs

**Day 7 of [365 AI Innovations](https://github.com/piyush1806/365-AI-Innovations).**
Generic pacing checkers apply the same rules to every channel. CliffCast
learns from *your* retention exports which segment traits your audience
actually punishes — sponsor reads, dead air, slow setup, CTA placement —
then audits your next draft before you post, with a counterfactual fix
and its modelled risk change for every risky segment. Local, offline,
no API key, no credits, Hindi/Hinglish aware.

## Why not the existing tools?
- Paid analytics (vidIQ Boost US$19/mo, 1of10 Basic US$19/mo, checked
  Dec 2026) research outliers/keywords; they cannot see your retention
  curve and do not audit a draft.
- Free retention skills analyse one published curve after the fact, or
  apply generic hook/cut-cadence rules of thumb to everyone.
- CliffCast's gap: **personalised, pre-publish, validated** — labels are
  your own worst-quartile drops, training shrinks toward editorial
  priors, and leave-one-video-out AUC/Brier tells you whether the model
  generalises to a new video of yours before you trust it.

## Quick start
```bash
pip install .            # zero runtime dependencies
cliffcast demo           # synthetic channel -> train -> audit
cliffcast audit examples/draft.srt --md        # cold-start priors
cliffcast train history.json --out model.json  # your exports
cliffcast audit draft.srt --model model.json --md
```

History bundle: JSON list of
`{"video_id", "segments": [{start,end,text,cuts?,energy_db?}],
"retention_csv": "<YouTube Studio / TikTok export>"}` (or
`"retention": [[t, pct], ...]`). Retention CSVs in seconds, mm:ss,
fraction or percent are auto-detected.

## How it works
Per segment: speaking-rate deviation, silence ratio, filler rate
(EN + Hinglish), repetition, question/number presence, CTA and sponsor
lexicons, hook cues, Hinglish ratio, caption density, position,
duration, cuts/min, audio-energy drop, sentence length → interpretable
logistic regression (pure stdlib) → risk + top drivers + counterfactual
fixes (cut dead air, drop fillers, add a cut, open with question/number,
split the line, move the CTA) re-scored through the same model.

Cold start uses generic priors and says **UNCALIBRATED** in every
report. Training refuses <20 labelled segments or a single class.

## Honest limits
The demo channel is synthetic with baked-in ground truth (LOVO AUC
0.938 there proves the loop, not real-world accuracy). Real accuracy
depends on your export quality, segment granularity and history size;
counterfactual deltas are model estimates, not measured outcomes.
No face/visual semantics yet — cuts and energy are optional signals
you supply (e.g. from ReelCut/HookFrame in this series).

## API / Docker
`pip install ".[api]"` then `uvicorn cliffcast.api:app` (`/health`,
`/train`, `/audit`), or `docker compose up`.

MIT licence. Architecture: [docs/architecture.md](docs/architecture.md).
