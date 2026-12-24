# CiteGate

**Runtime citation verification for RAG answers.** CiteGate checks every
factual sentence in a generated answer against the chunks it *actually
cites* — before the answer reaches a user — and returns `pass`, `warn` or
`block`, plus a repaired answer with unsupported sentences stripped.

Offline-first, stdlib-only core, no API key needed. An optional LLM judge
settles only the claims deterministic checks cannot.

## The problem

RAG models hallucinate citations: the source exists, the citation looks
credible, but the cited chunk does not support the claim — or the numbers
were invented, or a negation was flipped. 2026 research keeps confirming
this is a distinct failure from inventing references (FACTUM, ECIR 2026;
"Beyond Hallucinated References", Dec 2026). Offline evaluators such as
RAGAS measure faithfulness after the fact with an LLM judge; they do not
gate a live answer, and a judge call per sentence is too slow and costly
as the only line of defence.

CiteGate is the runtime gate in between: deterministic checks first
(citation exists? cited chunk supports it? numbers/dates match? negation
flipped? factual claim uncited?), LLM judge only for the grey zone.

## Quickstart

```bash
pip install .            # core, zero dependencies
citegate demo            # offline demo; exit code 3 = blocked answer
citegate verify --input examples/sample.json
```

```python
from citegate import Chunk, CiteGate

chunks = [Chunk("c1", "Revenue grew 12% in 2025. Margins improved to 14%.")]
report = CiteGate().verify("Revenue grew 12% in 2025 [c1]. Margins doubled to 30% [c1].", chunks)
report.verdict          # GateVerdict.BLOCK  (30% is contradicted by c1)
report.repaired_answer  # "Revenue grew 12% in 2025 [c1]."
report.to_dict()        # JSON-serialisable audit trail
```

## What it catches

| Status | Meaning |
|---|---|
| `supported` | cited chunk supports the claim, numbers match |
| `weakly_supported` | partial overlap only — judge/human territory |
| `unsupported` | cited chunk is not about this claim |
| `contradicted` | invented/mismatched number, or flipped negation |
| `missing_citation` | cited chunk id was never retrieved |
| `uncited` | factual claim with no citation |

It also names the *right* chunk when a claim is supported elsewhere
(`supported_elsewhere_by`) — the classic wrong-citation bug.

## Policy, API, judge

```python
from citegate import CiteGate, Policy, OpenAICompatibleJudge
gate = CiteGate(policy=Policy(min_supported_ratio=0.9, repair_mode="annotate"),
                judge=OpenAICompatibleJudge())  # key from CITEGATE_JUDGE_API_KEY
```

FastAPI sidecar: `pip install ".[api]"` then
`uvicorn citegate.api:app` → `POST /verify`, `GET /health`.
Docker: `docker compose up`.

CLI exit codes for CI: `0` pass, `2` warn, `3` block, `1` error.

## Honest limits

Lexical containment is not semantic entailment: heavy paraphrase scores
low (that is what the optional judge is for), and a claim can share words
with a chunk while subtly misrepresenting it. Sentence splitting and
factual-claim detection are heuristics. Treat CiteGate as a fast,
deterministic first gate with an audit trail — not a proof of truth.
See `docs/architecture.md`.

## Tests

```bash
pip install ".[dev,api]" && python -m pytest -q
```

MIT licensed.
