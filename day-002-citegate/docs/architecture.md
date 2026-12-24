# CiteGate architecture

## Problem and users
Teams shipping RAG (support copilots, enterprise search, FDE deployments)
need a pre-delivery gate: does each cited sentence actually follow from the
chunk it cites? Users: RAG/agent engineers, eval owners, regulated-domain
teams who need an audit trail per answer.

## Why existing tools leave a gap (research, Dec 2026)
- **FACTUM** (arXiv:2601.05866, submitted 9 Jan 2026, rev. 29 Mar 2026,
  ECIR 2026) detects citation hallucination mechanistically — needs model
  internals, unusable with hosted APIs.
- **Beyond Hallucinated References** (Dec 2026 benchmark) shows real-but-
  misused citations are the hard case and agentic retrieval is not
  universally better; it is a benchmark, not a runtime gate.
- **CiteAlign-Table** (6 Nov 2026) extends faithfulness to structured data
  (0.84 F1 vs 0.61 text-only) — evidence the field is moving to claim-level
  verification, but research code, not a product.
- **RT4CHART** (July 2026) decomposes answers into entailed / contradicted /
  baseless claims mapped back to spans — CiteGate adopts this label scheme.
- **RAGAS 0.4.x** scores faithfulness offline with an LLM judge:
  non-deterministic, per-claim cost, no pass/block/repair at serving time.

Gap: a deterministic, offline, framework-agnostic runtime gate with repair
and audit output, escalating only ambiguous claims to a judge.

## Data flow
```
answer + retrieved chunks
  -> split sentences, extract [citations]        (claims.py)
  -> factual-claim heuristic                      (claims.py)
  -> per claim, vs CITED chunks only:
       containment score, number/date check,
       entity presence, negation check            (support.py)
  -> wrong-citation hint: search uncited chunks   (verifier.py)
  -> grey-zone claims -> optional LLM judge       (judge.py)
  -> policy gate: pass / warn / block             (verifier.py)
  -> repaired answer (strip | annotate | none) + JSON audit report
```

## Design decisions
- **Cited-chunks-only scoring** is the point: scoring against all retrieved
  context (as faithfulness metrics do) passes wrong citations.
- **Hard fact checks before fuzzy score**: a mismatched number with decent
  overlap is `contradicted`, not `weakly_supported`.
- **Judge is escalation, not foundation**: cost/latency only on grey-zone
  claims; judge failure falls back to the deterministic verdict (or blocks,
  per policy) — never a silent pass.
- **Stdlib-only core**: zero-dependency adoption in any agent stack
  (LangGraph, Agent Framework, custom); FastAPI is an optional extra.
- **Repair, not just score**: stripping unsupported sentences lets a
  product degrade gracefully instead of failing the whole answer.

## Security / privacy / cost / scale
- No data leaves the process in offline mode; judge mode sends only the
  claim + its cited chunks, key from environment, never logged.
- Stateless and pure: scale horizontally; per-answer cost is O(sentences x
  cited chunks) token set operations — microseconds, no model call.
- Input validation: duplicate/empty chunk ids rejected; API returns 422.

## Limitations and roadmap
Lexical containment misses semantic entailment and subtle misrepresentation;
heuristics for sentence/factual detection; English-oriented stopwords.
Roadmap: NLI cross-encoder backend (local), structured/table claim checks
(CiteAlign-Table style), span-level highlighting, LangGraph/Agent Framework
middleware, calibration dataset + threshold tuning, multilingual stopwords.
