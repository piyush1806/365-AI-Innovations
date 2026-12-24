import pytest

from citegate import Chunk, CiteGate, ClaimStatus, GateVerdict, MockJudge, Policy
from citegate.cli import DEMO_ANSWER, DEMO_CHUNKS

C1 = Chunk("c1", "Revenue grew 12% in 2025, driven by subscription sales. "
                 "Profit margins improved slightly to 14%.")
C2 = Chunk("c2", "The company opened 40 new stores in India during 2025.")


def test_supported_answer_passes():
    r = CiteGate().verify("Revenue grew 12% in 2025 [c1].", [C1, C2])
    assert r.verdict is GateVerdict.PASS
    assert r.supported_ratio == 1.0
    assert r.claims[0].status is ClaimStatus.SUPPORTED


def test_invented_number_is_contradicted_and_blocks():
    r = CiteGate().verify("Profit margins doubled to 30% last year [c1].", [C1])
    assert r.claims[0].status is ClaimStatus.CONTRADICTED
    assert r.verdict is GateVerdict.BLOCK
    assert "30%" not in r.repaired_answer


def test_uncited_factual_claim_blocks():
    r = CiteGate().verify("The CEO announced a merger with Acme Corp yesterday.", [C1])
    assert r.claims[0].status is ClaimStatus.UNCITED
    assert r.verdict is GateVerdict.BLOCK


def test_missing_citation_id_blocks():
    r = CiteGate().verify("Revenue grew 12% in 2025 [c99].", [C1])
    assert r.claims[0].status is ClaimStatus.MISSING_CITATION
    assert r.verdict is GateVerdict.BLOCK


def test_wrong_citation_names_the_right_chunk():
    # Claim is true per c2, but cited to c1: classic citation hallucination.
    r = CiteGate().verify("The company opened 40 new stores in India [c1].", [C1, C2])
    claim = r.claims[0]
    assert claim.status in {ClaimStatus.UNSUPPORTED, ClaimStatus.WEAKLY_SUPPORTED,
                            ClaimStatus.CONTRADICTED}
    assert claim.supported_elsewhere_by == "c2"


def test_negation_flip_is_contradicted():
    chunk = Chunk("p1", "The plan includes priority email support for all users.")
    r = CiteGate().verify("The plan does not include priority email support [p1].", [chunk])
    assert r.claims[0].status is ClaimStatus.CONTRADICTED


def test_question_and_greeting_are_not_claims():
    r = CiteGate().verify("Hello there. Would you like more detail?", [C1])
    assert all(c.status is ClaimStatus.NOT_A_CLAIM for c in r.claims)
    assert r.verdict is GateVerdict.PASS


def test_demo_blocks_and_repairs():
    r = CiteGate().verify(DEMO_ANSWER, DEMO_CHUNKS)
    assert r.verdict is GateVerdict.BLOCK
    assert "Revenue grew 12%" in r.repaired_answer
    assert "30%" not in r.repaired_answer
    assert "merger" not in r.repaired_answer


def test_annotate_repair_keeps_flagged_sentences():
    gate = CiteGate(policy=Policy(repair_mode="annotate"))
    r = gate.verify("Revenue grew 99% in 2025 [c1].", [C1])
    assert "⚠" in r.repaired_answer


def test_lenient_policy_warns_instead_of_blocking():
    gate = CiteGate(policy=Policy(block_on_contradicted=False, max_unsupported=5,
                                  min_supported_ratio=0.0))
    r = gate.verify("Profit margins doubled to 30% last year [c1].", [C1])
    assert r.verdict is not GateVerdict.BLOCK


def test_duplicate_chunk_ids_rejected():
    with pytest.raises(ValueError, match="duplicate"):
        CiteGate().verify("Revenue grew [c1].", [C1, C1])


def test_empty_answer_is_pass_with_no_claims():
    r = CiteGate().verify("", [C1])
    assert r.claims == [] and r.verdict is GateVerdict.PASS


def test_judge_can_upgrade_weak_claim():
    chunk = Chunk("c1", "The drug reduced symptoms in most trial participants.")
    answer = "Patients generally felt better after taking the medication [c1]."
    plain = CiteGate().verify(answer, [chunk])
    judged = CiteGate(judge=MockJudge("supported")).verify(answer, [chunk])
    if plain.claims[0].status is not ClaimStatus.SUPPORTED:
        assert judged.claims[0].status is ClaimStatus.SUPPORTED
        assert judged.claims[0].judge_label == "supported"


def test_judge_not_called_for_clearly_supported_claim():
    judge = MockJudge()
    CiteGate(judge=judge).verify("Revenue grew 12% in 2025 [c1].", [C1])
    assert judge.calls == []


def test_report_is_json_serialisable():
    import json
    r = CiteGate().verify(DEMO_ANSWER, DEMO_CHUNKS)
    parsed = json.loads(json.dumps(r.to_dict()))
    assert parsed["verdict"] == "block"
    assert parsed["claims"][0]["status"] == "supported"
