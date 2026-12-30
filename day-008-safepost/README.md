# SafePost (Day 8 of 365 AI Innovations)

**Pre-publish brand-safety + ASCI disclosure audit for Indian creators.**
Paid brand-safety platforms (CreatorScore, DataAtScale Creator Brand Scan,
CreatorIQ SafeIQ — checked Dec 2026) vet a creator's *already-published
history* for brands and agencies, at $6/report to ~$299/mo. Nobody checks
the creator's *own draft* before it goes live, locally, against India's
ASCI influencer rules. SafePost does — offline, no upload, no credits.

## What it checks

- **Disclosure (ASCI):** any material connection (paid, free product incl.
  unsolicited, affiliate, discount, trip, barter, family/employee) needs a
  label, even for an honest review. Accepted labels only — `#collab`,
  `#gifted`, `#partner`, `#sp` are flagged as invalid. Label must be upfront
  in the caption (not buried in hashtags / behind "more"); the platform paid
  tag is additional, not a substitute. On-screen duration bands: ≤15s → ≥3s,
  15s–2min → ≥⅓ of duration, ≥2min → whole brand segment.
- **Risky claims with negation handling:** guaranteed returns, "double your
  money", disease cures, quantified weight loss, "100% safe / no side
  effects", earnings promises, gambling/alcohol adjacency. *"Returns are
  not guaranteed"* and *"this does not cure diabetes"* correctly pass.
- **Finance/health qualification warnings** (ASCI Apr 2025 update).
- **Profanity, English + Hinglish, incl. masked forms** (`f*ck`), returned
  as timestamped **bleep ranges** for your edit.
- **Personal-data leaks:** Indian mobile numbers, emails, UPI ids in caption
  or transcript (evidence is redacted in the report).

Output: transparent 0–100 score, verdict (`publish` / `fix_first` / `hold`),
findings with evidence + exact fix, a disclosure plan (caption prefix +
required on-screen seconds), and a **corrected caption** ready to paste.

> Screening aid, not legal advice. Verify against the current ASCI text.

## Quick start

```bash
PYTHONPATH=src python3 -m safepost.cli demo          # bundled risky draft
PYTHONPATH=src python3 -m safepost.cli audit examples/draft.json
PYTHONPATH=src python3 -m safepost.cli audit draft.json --json
```

Exit code is non-zero unless the verdict is `publish`, so it drops into a
pre-publish CI/hook step. Draft JSON schema: see `examples/draft.json`
(`caption`, timestamped `segments`, `duration_s`, `material_connection`,
`brand_names`, `platform_paid_label`, `on_screen_label_seconds`, `category`).

Library:

```python
from safepost import Draft, MaterialConnection, audit
result = audit(Draft(caption="New drop #collab",
                     material_connection=MaterialConnection.PAID))
print(result.score, result.verdict, result.corrected_caption)
```

API (optional): `pip install -e '.[api]'` then
`uvicorn safepost.api:app` → `POST /audit`, `GET /health`.
Docker: `docker compose up --build`.

## Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v   # stdlib only
```

Core has zero dependencies; FastAPI is an optional extra and its test skips
cleanly without it. An optional LLM rewriter interface ships with an offline
mock (`src/safepost/llm.py`) — the audit never needs a key.

## Limits (honest)

Rule-based, not a lawyer and not a vision model: it reads caption +
transcript, so on-screen text, logos and audio tone are out of scope.
Claim/profanity lists are starter sets (configurable in code); sarcasm and
quotation can still false-positive. ASCI rules are encoded from dated
secondary summaries (see `docs/architecture.md`) — re-verify before relying
on them for a paid campaign.

## Roadmap

ASCI/FTC/EU rule packs as data files · on-screen-text OCR input · ReelCut
integration (auto-bleep + burn disclosure overlay) · brand brief checker
(competitor mentions vs exclusivity list) · Hindi (Devanagari) claim patterns.

MIT licensed. Part of the 365 AI Innovations series (Day 8, 2026-12-30).
