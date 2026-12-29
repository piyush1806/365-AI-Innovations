# CliffCast architecture

## Problem / users
Creators iterate on retention blind: platform analytics show where
viewers left *after* publishing; paid tools research other channels;
generic pacing rules ignore that each audience punishes different
things. Users: short/long-form creators (incl. Hindi/Hinglish) and
pipelines (ReelCut/ClearTake/HookFrame outputs) wanting a pre-publish
gate. Unique value: personalised cliff model + honest validation +
counterfactual fixes, fully local.

## Data flow
Retention CSV + transcript (SRT/JSON) per past video
→ align curve to segments (linear interpolation)
→ label worst-quartile drops (≥1.5 pts, per-video relative)
→ 16 deterministic features/segment
→ logistic regression (standardised, L2 shrink to editorial priors)
→ leave-one-video-out AUC/Brier
→ audit draft: risk, drivers (weight × standardised feature),
  counterfactual edits re-extracted and re-scored, ranked fixes.

## Stack justification
Python stdlib only for the core: the model is deliberately small and
interpretable (a creator must see *why*), installs anywhere, tests run
without keys/GPU. FastAPI is an optional extra; Docker packages the
API. No LLM in the loop — an optional rewriter endpoint is named in
`.env.example` but nothing depends on it, so scores are reproducible.

## Agentic workflow
Designed as a gate an agent can call: `train` once per channel,
`audit` per draft, JSON in/out, exit code 2 on bad input, drivers and
fixes machine-readable for an editor agent to apply and re-audit.

## Security / privacy / cost / scale
Transcripts and retention data never leave the machine; no
credentials anywhere; model file is plain JSON weights. Training is
O(epochs × segments × features) — milliseconds-to-seconds for a
channel's history; audit is linear. Cost: zero marginal.

## Failure modes (stated, not hidden)
- Small/single-class history → training refuses, priors stay labelled
  UNCALIBRATED.
- Correlated features can flip a weight's sign; drivers show the
  model's reasoning, not causality.
- Retention exports at coarse granularity blur segment labels.
- Counterfactuals estimate risk change under the model; only a
  published A/B proves a fix worked. Roadmap: outcome logging to
  close that loop, visual/face signals, per-format models
  (Shorts vs long-form), isotonic calibration.
