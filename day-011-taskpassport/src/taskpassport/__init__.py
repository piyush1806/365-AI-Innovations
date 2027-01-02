"""TaskPassport — intent-bound authorisation for MCP/agent tool calls.

Day 11 of 365 AI Innovations. Core is stdlib-only; FastAPI is optional.

Logging: modules log under the "taskpassport.*" namespace and install no
handlers — configure logging in your application (the CLI does, at WARNING).
"""
import logging

from .errors import ExpiredError, PolicyError, SignatureError, TaskPassportError
from .gate import Gate
from .inspector import Inspector, cosine_similarity
from .models import (ArgConstraint, Passport, Provenance, ToolCall, ToolGrant,
                     Verdict)
from .passport import create_passport, issue_passport, sign_passport, verify_token
from .provenance import ProvenanceRegistry

logging.getLogger("taskpassport").addHandler(logging.NullHandler())

__version__ = "0.1.0"
__all__ = [
    "ArgConstraint", "ExpiredError", "Gate", "Inspector", "Passport",
    "PolicyError", "Provenance", "ProvenanceRegistry", "SignatureError",
    "TaskPassportError", "ToolCall", "ToolGrant", "Verdict",
    "cosine_similarity", "create_passport", "issue_passport",
    "sign_passport", "verify_token",
]
