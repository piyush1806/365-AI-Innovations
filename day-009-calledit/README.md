# CalledIt — seal the call, score the call

**Day 9 of [365 AI Innovations](https://github.com/piyush1806/365-AI-Innovations).**
A local, free prediction ledger for creators: before you publish, log your call —
probability this post beats your rolling median, the hook/thumbnail/retention
scores behind it, the variant you chose. After 7 days, record the actuals.
CalledIt then tells you, with proper calibration maths, **which of your signals
actually predict on your channel and which are noise**.

## Why this exists (the gap, checked 31 Dec 2026)

- Paid predictors score your video but never close the loop on *your* channel:
  the best public virality model is ~0.62–0.64 AUC, and tools like 1of10
  (Basic $19/mo, Dec 2026) / vidIQ (Boost $199/yr) find outliers in *other*
  channels — they cannot see your impressions, CTR or retention.
- YouTube's own Test & Compare A/B-tests up to 3 titles/thumbnails on real
  viewers, but **not for Shorts**, and it tests packaging, not your judgement.
- Instagram creators get no A/B test at all, and every pre-publish score
  (hook score, retention-cliff risk, thumbnail score — Days 6–7 of this
  series) is an untested opinion until someone logs prediction vs outcome.
- Hindsight kills learning: after a hit, everyone "knew it". CalledIt seals
  each call with SHA-256 at registration and refuses edits, duplicates and
  back-dated outcomes.

## What it does

| Piece | Detail |
|---|---|
| Sealed ledger | SQLite, append-only; SHA-256 seal per prediction; outcome-before-prediction refused (leakage guard) |
| Fair label | "Outperformed" = views > median of *prior* posts only (≥3 priors, else unlabelled) — no future leakage |
| Calibration | Brier score + skill vs base rate, log loss, AUC, ECE, reliability bins |
| Signal trust | Spearman ρ per logged feature vs log-views, shrunk for small n (`ρ·n/(n+8)`) so 4 lucky posts can't crown a signal; inverted signals (e.g. cliff risk) labelled as such |
| Hook check | Offline TF-IDF cosine of a draft hook vs past winners/losers (Hindi/Hinglish tokens included), no API key |
| Import/export | Outcomes CSV from platform exports; full ledger CSV out |
| Surfaces | CLI (stdlib-only core) + optional FastAPI |

## Quick start

```bash
pip install .            # core: no dependencies
calledit demo            # labelled synthetic end-to-end run

# Before publishing:
calledit call reel-2026-12-31 "Boss ne bola weekend bhi kaam hai" \
  --hook "boss ne bola weekend bhi kaam hai" --p 0.72 \
  --features hook_score=86,cliff_risk=0.28,thumb_score=64

# 7 days later:
calledit outcome reel-2026-12-31 18400 --likes 920 --shares 140 --retention 58.5
# …or bulk: calledit import examples/outcomes.csv

calledit report          # calibration + which signals to trust
calledit hook "boss ne bola sunday bhi office aao"   # draft-hook check
```

Optional API: `pip install ".[api]"` then
`uvicorn calledit.api:app` (`POST /calls`, `POST /outcomes`, `GET /report`, `GET /hook`).
Docker: `docker compose up`.

## Honest limits

- Calibration needs volume: under ~10 scored calls it is indicative only, and
  the report says so. Aim for 20+.
- Correlation is not causation: a trusted signal may proxy for topic or posting
  time. CalledIt ranks signals; it does not prove them.
- The hook score is TF-IDF similarity, not an embedding model — good for
  "sounds like my winners", blind to paraphrase. An embedding backend is roadmap.
- Views at a fixed horizon only; a post that pops on day 20 looks like a miss
  at day 7. Record a second horizon (e.g. `--horizon-hours 720`) if that matters.
- Single-user local SQLite by design; no auth on the optional API — keep it on
  localhost/your network.

## Roadmap

- Embedding hook similarity (local model) behind the same interface
- Auto-import from Instagram/YouTube exports with column mapping presets
- Variant head-to-heads (which thumbnail style wins, with significance)
- Drift alerts: "hook_score stopped predicting in the last 15 posts"
- Feed trust weights back into HookFrame/CliffCast scoring

MIT © 2026 Piyush Saluja. Day 9/365.
