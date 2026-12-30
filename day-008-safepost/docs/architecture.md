# SafePost architecture

## Problem / users
Indian creators and small agencies post sponsored reels without a compliance
check. ASCI investigated 1,173 influencer ads Apr–Sep 2025 and 98% needed
changes (secondary summary, checked 2026-12-30). Existing paid tools
(CreatorScore $9.99/mo+, DataAtScale Creator Brand Scan $6/report, CreatorIQ
SafeIQ enterprise, HypeAuditor $299/mo — pricing as reported Dec 2026) scan
*published history* for brands vetting creators. Gap: a local, free,
pre-publish check of the creator's own draft, India rules first, Hinglish
aware, with fixes (corrected caption, overlay seconds, bleep ranges) rather
than only a score. Caption-QC and gaze-correction were researched and
rejected the same day: both already have free options (caption checkers;
CapCut eye contact).

## Sources (checked 2026-12-30)
- ASCI influencer guidelines summaries: caegis.club checklist (reviewed
  25 Nov 2026), naspenhq.com 2026 checklist, influtalk.com (read 27 Dec 2026),
  lexfolio.in — labels, placement, duration bands, Apr 2025 finance/health.
- Brand-safety market: boardofcreators.com CreatorScore piece (pricing as of
  8 Dec 2026), dataatscale.com Creator Brand Scan, creatorscore.io ranking
  (Oct 2026). Vendor claims, not independently verified.
- Rejected alternatives: gazefix.com eye-contact comparison; caption-checker
  (GitHub, MIT) and similar free caption QC tools.

## Data flow
Draft (caption + timestamped transcript segments + connection metadata)
→ disclosure engine → claims engine (negation/disclaimer aware)
→ language/privacy engine → transparent scoring (blocker −25, warning −10,
info −3, per-rule cap 40) → verdict + disclosure plan + corrected caption +
bleep ranges → Markdown/JSON via CLI, library, or FastAPI.

## Design choices
- **Deterministic core, LLM optional.** Compliance checks must be auditable
  and reproducible; an LLM would add cost, latency and non-determinism.
  `llm.py` is an offline mock rewriter behind an env-gated interface.
- **Zero-dependency core** (stdlib) so it runs in any edit pipeline/CI;
  FastAPI is an optional extra, Docker provided.
- **Evidence + fix on every finding**, personal data redacted in evidence.
- **Negation windows** before claim matches: the safe phrasing must pass.

## Security / privacy / cost / scale
Runs fully local; drafts (often unreleased sponsored content) never leave
the machine. No credentials in code; `.env.example` names only. Stateless
audit → trivially horizontally scalable as an API; per-draft cost is ~0.

## Limits
Transcript/caption only (no OCR/vision/audio tone). Starter word/claim
lists. Rules from secondary summaries — not legal advice.
