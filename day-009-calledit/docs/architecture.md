# CalledIt architecture

## Problem / users
Creators (esp. Shorts/Reels, where platform A/B testing is absent or limited)
make pre-publish judgements — hook, thumbnail, pacing scores — that are never
scored against outcomes, so they cannot learn which signals work on their own
channel. Paid outlier/prediction tools analyse other channels and cannot see
private CTR/retention; they also never audit the creator's own calls.

## Unique value
An immutable, leakage-guarded prediction ledger + calibration statistics
(Brier skill, AUC, ECE) + per-signal trust ranking with small-sample shrinkage,
fully local and free. It turns Days 4–8 tools (ReelCut, ClearTake, HookFrame,
CliffCast, SafePost) from opinions into measured instruments.

## Data flow
```
pre-publish:  call (p_outperform, features, hook, variant) ──SHA-256 seal──▶ SQLite
publish ──▶ platform ──7d──▶ outcome (views/likes/shares/retention) ──▶ SQLite
report:  join chronologically → baseline = median(prior views only)
         → label, Brier/AUC/ECE/bins, feature trust (Spearman, shrunk)
hook:    TF-IDF cosine vs past hooks, log-views weighted
```

## Modules
- `models.py` — Prediction (sealed), Outcome, validation
- `ledger.py` — SQLite append-only store, leakage/duplicate guards, CSV in/out
- `calibration.py` — Brier/log-loss/AUC/ECE/bins, Spearman, feature trust, TF-IDF hook score
- `cli.py` / `api.py` (optional FastAPI) / `demo.py` (labelled synthetic)

## Stack justification
Stdlib-only Python core: zero install friction, runs anywhere, tests need no
keys or network. SQLite: single-file, local-first privacy (channel data never
leaves the machine). FastAPI optional for agent/tool integration. No LLM in the
loop by design — calibration is arithmetic, and an LLM narrating it would add
cost and hallucination risk; the report JSON is agent-ready if wanted.

## Security / privacy / cost / scale
No credentials, no network in core, no uploads. API has no auth (documented —
localhost only). Cost: $0. Scale: thousands of posts trivially; AUC is O(P·N)
over scored calls, fine at creator scale.

## Agentic workflow
An agent can: register calls from HookFrame/CliffCast outputs before publish,
import outcome CSVs weekly, read `/report`, and adjust which signals it weights
when recommending hooks — a measured feedback loop instead of vibes.
