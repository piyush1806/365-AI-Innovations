"""CiteGate — runtime citation verification for RAG answers."""
from .judge import JudgeError, JudgeVerdict, MockJudge, OpenAICompatibleJudge
from .models import Chunk, ClaimStatus, ClaimVerdict, GateVerdict, Policy, VerificationReport
from .verifier import CiteGate

__version__ = "0.1.0"
__all__ = ["CiteGate", "Chunk", "ClaimStatus", "ClaimVerdict", "GateVerdict",
           "Policy", "VerificationReport", "JudgeError", "JudgeVerdict",
           "MockJudge", "OpenAICompatibleJudge", "__version__"]
