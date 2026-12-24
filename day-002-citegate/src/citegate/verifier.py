"""CiteGate verifier: gate a RAG answer on its own citations, before it ships."""
from __future__ import annotations

import logging
from collections import Counter

from .claims import extract_citations, is_factual_claim, split_sentences, strip_citations
from .judge import EntailmentJudge, JudgeError
from .models import Chunk, ClaimStatus, ClaimVerdict, GateVerdict, Policy, VerificationReport
from .support import score_support

log = logging.getLogger(__name__)

SUPPORTED_AT = 0.55    # containment at/above which a claim counts as supported
WEAK_AT = 0.35         # below this, the cited chunk is not really about the claim
_BAD = {ClaimStatus.UNSUPPORTED, ClaimStatus.UNCITED,
        ClaimStatus.CONTRADICTED, ClaimStatus.MISSING_CITATION}


class CiteGate:
    """Verify every factual sentence against the chunks it actually cites.

    >>> gate = CiteGate()
    >>> report = gate.verify("Revenue grew 12% in 2025 [c1].",
    ...                      [Chunk("c1", "Revenue grew 12% in 2025.")])
    >>> report.verdict.value
    'pass'
    """

    def __init__(self, policy: Policy | None = None,
                 judge: EntailmentJudge | None = None):
        self.policy = policy or Policy()
        self.judge = judge

    # -- public ---------------------------------------------------------
    def verify(self, answer: str, chunks: list[Chunk]) -> VerificationReport:
        if answer is None:
            raise ValueError("answer must not be None")
        by_id: dict[str, Chunk] = {}
        for chunk in chunks:
            if chunk.id in by_id:
                raise ValueError(f"duplicate chunk id {chunk.id!r}")
            by_id[chunk.id] = chunk

        verdicts: list[ClaimVerdict] = []
        judge_errors: list[str] = []
        for sentence in split_sentences(answer):
            verdicts.append(self._verify_sentence(sentence, by_id, judge_errors))

        factual = [v for v in verdicts if v.status is not ClaimStatus.NOT_A_CLAIM]
        supported = sum(1 for v in factual if v.status is ClaimStatus.SUPPORTED)
        ratio = round(supported / len(factual), 4) if factual else 1.0
        counts = dict(Counter(v.status.value for v in verdicts))
        gate = self._gate(factual, ratio, judge_errors)
        repaired = self._repair(verdicts)
        log.info("citegate verdict=%s ratio=%.2f counts=%s", gate.value, ratio, counts)
        return VerificationReport(gate, verdicts, repaired, ratio, counts, judge_errors)

    # -- per-sentence ---------------------------------------------------
    def _verify_sentence(self, sentence: str, by_id: dict[str, Chunk],
                         judge_errors: list[str]) -> ClaimVerdict:
        citations = extract_citations(sentence)
        plain = strip_citations(sentence)
        if not is_factual_claim(sentence):
            return ClaimVerdict(sentence, ClaimStatus.NOT_A_CLAIM, citations,
                                reasons=["not a factual claim"])
        if not citations:
            status = ClaimStatus.UNCITED if self.policy.require_citations \
                else ClaimStatus.WEAKLY_SUPPORTED
            return ClaimVerdict(sentence, status, citations,
                                reasons=["factual claim with no citation"])
        missing = [c for c in citations if c not in by_id]
        if missing:
            return ClaimVerdict(sentence, ClaimStatus.MISSING_CITATION, citations,
                                reasons=[f"cited chunk(s) not retrieved: {missing}"])

        cited = [by_id[c] for c in citations]
        scored = [(score_support(plain, ch.text), ch) for ch in cited]
        best, best_chunk = max(scored, key=lambda p: p[0].score)
        reasons: list[str] = []
        status: ClaimStatus

        if best.number_mismatches and best.score >= WEAK_AT:
            status = ClaimStatus.CONTRADICTED
            reasons.append(f"number(s) {sorted(best.number_mismatches)} not in cited chunk")
        elif best.negation_mismatch and best.score >= 0.5:
            status = ClaimStatus.CONTRADICTED
            reasons.append("negation in claim does not match cited chunk")
        elif best.score >= SUPPORTED_AT and not best.number_mismatches:
            status = ClaimStatus.SUPPORTED
            reasons.append(f"containment {best.score:.2f} vs [{best_chunk.id}]")
        elif best.score >= WEAK_AT:
            status = ClaimStatus.WEAKLY_SUPPORTED
            reasons.append(f"only partial overlap {best.score:.2f} vs [{best_chunk.id}]")
        else:
            status = ClaimStatus.UNSUPPORTED
            reasons.append(f"cited chunk(s) do not support claim (best {best.score:.2f})")
        if best.missing_entities:
            reasons.append(f"entit(ies) absent from cited chunk: {sorted(best.missing_entities)}")

        elsewhere = None
        if status in {ClaimStatus.UNSUPPORTED, ClaimStatus.WEAKLY_SUPPORTED}:
            for ch in by_id.values():
                if ch.id in citations:
                    continue
                alt = score_support(plain, ch.text)
                if alt.score >= SUPPORTED_AT and not alt.number_mismatches:
                    elsewhere = ch.id
                    reasons.append(f"wrong citation: supported by uncited [{ch.id}]")
                    break

        verdict = ClaimVerdict(sentence, status, citations, best.score,
                               best_chunk.id, elsewhere, reasons)
        # Only spend a judge call where deterministic checks are inconclusive.
        if self.judge is not None and status in {
                ClaimStatus.WEAKLY_SUPPORTED, ClaimStatus.UNSUPPORTED}:
            self._apply_judge(verdict, plain, cited, judge_errors)
        return verdict

    def _apply_judge(self, verdict: ClaimVerdict, plain: str,
                     cited: list[Chunk], judge_errors: list[str]) -> None:
        assert self.judge is not None
        try:
            jv = self.judge.judge(plain, cited)
        except JudgeError as exc:
            judge_errors.append(str(exc))
            verdict.reasons.append("judge unavailable; deterministic verdict kept")
            return
        verdict.judge_label, verdict.judge_rationale = jv.label, jv.rationale
        if jv.label == "supported" and jv.confidence >= 0.6:
            verdict.status = ClaimStatus.SUPPORTED
            verdict.reasons.append(f"judge: supported ({jv.confidence:.2f})")
        elif jv.label == "contradicted" and jv.confidence >= 0.6:
            verdict.status = ClaimStatus.CONTRADICTED
            verdict.reasons.append(f"judge: contradicted ({jv.confidence:.2f})")
        else:
            verdict.reasons.append(f"judge: {jv.label} ({jv.confidence:.2f}), not decisive")

    # -- gate + repair --------------------------------------------------
    def _gate(self, factual: list[ClaimVerdict], ratio: float,
              judge_errors: list[str]) -> GateVerdict:
        if judge_errors and self.policy.judge_failure == "block":
            return GateVerdict.BLOCK
        statuses = [v.status for v in factual]
        if self.policy.block_on_contradicted and ClaimStatus.CONTRADICTED in statuses:
            return GateVerdict.BLOCK
        if self.policy.block_on_missing_citation and \
                ClaimStatus.MISSING_CITATION in statuses:
            return GateVerdict.BLOCK
        bad = sum(1 for s in statuses if s in {ClaimStatus.UNSUPPORTED,
                                               ClaimStatus.UNCITED})
        if bad > self.policy.max_unsupported:
            return GateVerdict.BLOCK
        if factual and ratio < self.policy.min_supported_ratio:
            return GateVerdict.WARN
        if ClaimStatus.WEAKLY_SUPPORTED in statuses or judge_errors:
            return GateVerdict.WARN
        return GateVerdict.PASS

    def _repair(self, verdicts: list[ClaimVerdict]) -> str:
        if self.policy.repair_mode == "none":
            return " ".join(v.sentence for v in verdicts)
        kept: list[str] = []
        for v in verdicts:
            if v.status in _BAD:
                if self.policy.repair_mode == "annotate":
                    kept.append(f"{v.sentence} [⚠ {v.status.value}]")
                # strip mode: drop the sentence entirely
            else:
                kept.append(v.sentence)
        return " ".join(kept).strip()
