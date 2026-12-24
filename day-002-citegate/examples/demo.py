"""Library demo: gate a RAG answer, then serve the repaired version."""
from citegate import Chunk, CiteGate

chunks = [
    Chunk("c1", "Revenue grew 12% in 2025. Profit margins improved to 14%."),
    Chunk("c2", "The company opened 40 new stores in India during 2025."),
]
answer = ("Revenue grew 12% in 2025 [c1]. "
          "The company opened 40 new stores in India [c1]. "   # wrong citation
          "Profit margins doubled to 30% [c1].")               # invented number

report = CiteGate().verify(answer, chunks)
print(report.verdict.value, report.counts)
for claim in report.claims:
    print(claim.status.value, "|", claim.sentence, "|", "; ".join(claim.reasons))
print("\nServe this instead:\n", report.repaired_answer)
