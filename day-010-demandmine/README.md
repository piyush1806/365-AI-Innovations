# DemandMine — Day 10 of 365 AI Innovations

**Your next video is already in your comments. DemandMine mines it out.**

Creators pay for idea tools (vidIQ Boost $19/mo, TubeBuddy Legend $32.99/mo
monthly-billed, US list prices checked 26 Oct 2026 on vidIQ's comparison page)
that guess topics from other channels, while their own comment section — the
only place viewers state exactly what they want — gets a word cloud
(TubeBuddy) or nothing (vidIQ lists no comment-mining tool). Open-source
comment tools mostly do sentiment dashboards. DemandMine does the missing job,
locally and free:

- **Demand, not sentiment** — classifies every comment as question / request /
  confusion / complaint / praise / spam, in English, Hinglish and Devanagari
  ("samajh nahi aaya" outranks a plain question: it is a fix-this signal).
- **Counts people, not shouting** — duplicate and copy-paste comments are
  filtered, terms get one vote per author, and the score leads with unique
  viewers, then likes, recency (30-day half-life), unanswered ratio and
  cross-video spread. Every score shows its parts.
- **Already-covered check** — clusters are compared with your past titles /
  transcripts; a topic you already made is penalised and flagged as
  "make a part 2", not silently re-recommended.
- **Evidence-backed briefs** — ranked next-video briefs with a Hinglish title,
  hook, outline built from the actual viewer questions, suggested format
  (Short vs long) and anonymised evidence quotes.
- **Local-first, ₹0** — stdlib-only core, no uploads, no credits. Optional:
  fetch comments with your own YouTube Data API key (`commentThreads.list`
  is 1 quota unit/page), or polish titles with any OpenAI-compatible LLM.
  Both fall back to offline behaviour.

## Quick start

```bash
PYTHONPATH=src python3 -m demandmine.cli demo          # bundled sample (32 comments)
PYTHONPATH=src python3 -m demandmine.cli analyze examples/sample_comments.json \
    --catalog examples/catalog.json --out briefs.md
PYTHONPATH=src python3 -m demandmine.cli analyze comments.csv --json
# optional, with your own key:
YOUTUBE_API_KEY=... PYTHONPATH=src python3 -m demandmine.cli fetch VIDEO_ID --out comments.json
```

Input: JSON list, YouTube API `commentThreads` shape, JSONL or CSV with
`text, author, likes, published_at, video_id, reply_count` (aliases accepted).
Catalog: JSON `{"videos": [{"title": ..., "transcript": ...}]}`.

## API (optional)

```bash
pip install -e ".[api]" && uvicorn demandmine.api:app --host 127.0.0.1 --port 8010
# POST /analyze {"comments": [...], "catalog": [...]}  ·  GET /health
```

No auth is built in — keep it on localhost or behind your own gateway.

## Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests   # 23 tests, no keys needed
```

## Limits (honest)

Rule-based intent + TF-IDF clustering, not embeddings: paraphrases with no
shared words can split into sibling clusters (a merge pass helps). Hinglish
synonym folding covers common finance vocabulary, not all dialects. Scores
rank *stated* demand — silent viewers may want something else; pair with
CalledIt (Day 9) to log the prediction and learn. Comment fetch needs your
own API key and quota; exports work without one.

MIT licence. Part of the 365 AI Innovations series.
