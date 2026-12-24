from citegate.claims import extract_citations, is_factual_claim, split_sentences
from citegate.support import extract_numbers, score_support


def test_split_keeps_citations_and_decimals():
    s = split_sentences("Growth was 3.14% in Q1 [c1]. It slowed later [c2].")
    assert len(s) == 2 and "[c1]" in s[0]


def test_citation_formats():
    assert extract_citations("A [c1] and B [cite:c2] and C [1] and again [c1].") == \
        ["c1", "c2", "1"]


def test_factual_detection():
    assert is_factual_claim("Revenue grew 12% in 2025 [c1].")
    assert not is_factual_claim("Would you like more detail?")
    assert not is_factual_claim("I don't know the answer to that.")


def test_number_normalisation():
    assert extract_numbers("paid 1,200 rupees, up 12 percent") == {"1200", "12%"}


def test_support_score_high_for_paraphrase_low_for_unrelated():
    claim = "The company opened 40 new stores in India"
    assert score_support(claim, "40 new stores were opened in India by the company.").score >= 0.55
    assert score_support(claim, "Revenue grew from subscription sales.").score < 0.35


def test_number_mismatch_detected():
    r = score_support("Margins reached 30%", "Margins improved to 14%.")
    assert r.number_mismatches == {"30%"}
