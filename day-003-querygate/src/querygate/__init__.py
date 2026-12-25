"""QueryGate — pre-execution guardrail for data-agent / text-to-SQL queries."""
from .explain import explain, explain_offline
from .guard import QueryGate
from .models import Decision, Finding, Policy, Schema, Severity, Verdict
from .parser import parse

__version__ = "0.1.0"
__all__ = ["QueryGate", "Policy", "Schema", "Verdict", "Finding", "Decision",
           "Severity", "parse", "explain", "explain_offline", "__version__"]
