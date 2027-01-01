# DemandMine architecture

## Problem / users
Solo and faceless-channel creators deciding what to make next. Paid idea
tools infer topics from competitors; comment tools stop at word clouds,
canned replies or sentiment. The audience's own questions/requests/confusion
— especially Hinglish, which English NLP handles poorly — are unmined.

## Data flow
```
export / YouTube API ─> ingest (JSON/JSONL/CSV/API shape)
  ─> dedupe (same author + same text, keep most-liked)
  ─> classify intent (rules, EN/Hinglish/Devanagari; spam out)
  ─> normalise + synonym-fold + TF-IDF ─> leader clustering + merge pass
  ─> score (unique authors ≫ likes, recency half-life, unanswered, spread,
     confusion bonus, already-covered penalty vs catalog TF-IDF)
  ─> briefs (title/hook/outline/format/evidence) ─> Markdown / JSON / API
optional LLM title polish (OpenAI-compatible, env key, offline fallback)
```

## Key decisions
- **People over comments**: unique-author-led scoring and one-vote-per-author
  terms stop one loud viewer or copy-paste spam from buying the roadmap.
- **Transparent rules over a black box**: every label/score part is auditable;
  a creator can disagree with a number they can see.
- **Stdlib-only core**: runs anywhere, ₹0, comments never leave the machine
  (privacy: authors anonymised by default, evidence truncated).
- **Agentic fit**: `analyze()` is a pure function with structured output —
  an agent can call it weekly, feed briefs to HookFrame/CliffCast, and log
  the chosen topic in CalledIt to close the prediction loop.

## Security / privacy / cost / scale
No bundled credentials; keys only via environment. API surface is
unauthenticated by design (localhost). TF-IDF clustering is O(n·k); fine for
10⁵ comments on a laptop, shard by video beyond that. Cost is zero offline;
YouTube fetch is 1 quota unit per 100-comment page.

## Roadmap
Embedding clustering backend · Instagram/Shorts comment import presets ·
demand drift alerts (rising vs fading topics) · reply-draft queue for
unanswered clusters · CalledIt outcome feedback into score weights.
