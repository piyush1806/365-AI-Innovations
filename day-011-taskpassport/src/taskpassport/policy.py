"""Deterministic policy checks: tool grant, resource scope, arg constraints.

These checks never depend on a model. Any violation is a hard deny, and an
unknown constraint kind fails closed rather than being skipped.
"""
from __future__ import annotations

import fnmatch
import logging
import re

from .models import ArgConstraint, Passport, ToolCall, ToolGrant

logger = logging.getLogger("taskpassport.policy")

KNOWN_CONSTRAINTS = {
    "allowlist", "pattern", "prefix", "max_value", "max_length",
    "forbid_substrings",
}


def find_grant(passport: Passport, tool: str) -> ToolGrant | None:
    for grant in passport.grants:
        if grant.tool == tool:
            return grant
    return None


def check_resource(grant: ToolGrant, resource: str) -> bool:
    """True if resource matches any fnmatch pattern in the grant."""
    patterns = grant.resource_patterns or []
    return any(fnmatch.fnmatch(resource or "", p) for p in patterns)


def _constraint_ok(constraint: ArgConstraint, value) -> bool:
    kind = constraint.kind
    if kind == "allowlist":
        allowed = constraint.values or []
        return value in allowed or str(value) in [str(v) for v in allowed]
    if kind == "pattern":
        if not constraint.pattern:
            return False
        try:
            return re.fullmatch(constraint.pattern, str(value)) is not None
        except re.error:
            logger.warning("invalid regex in constraint for %s", constraint.arg)
            return False
    if kind == "prefix":
        return constraint.prefix is not None and str(value).startswith(constraint.prefix)
    if kind == "max_value":
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return False
        return constraint.max_value is not None and value <= constraint.max_value
    if kind == "max_length":
        return constraint.max_length is not None and len(str(value)) <= constraint.max_length
    if kind == "forbid_substrings":
        haystack = str(value).lower()
        return not any(s.lower() in haystack
                       for s in (constraint.forbid_substrings or []))
    logger.warning("unknown constraint kind %r for arg %s — failing closed",
                   kind, constraint.arg)
    return False


def check_arg_constraints(grant: ToolGrant, call: ToolCall) -> list[str]:
    """Return ARG_CONSTRAINT_VIOLATED:<arg> codes for every violation.

    A constrained argument that is missing from the call is a violation
    (fail closed): the grant scoped that argument, so its absence is not
    silently treated as in-scope.
    """
    reasons: list[str] = []
    for constraint in grant.arg_constraints:
        if constraint.arg not in call.args:
            reasons.append(f"ARG_CONSTRAINT_VIOLATED:{constraint.arg}")
            continue
        if not _constraint_ok(constraint, call.args[constraint.arg]):
            reasons.append(f"ARG_CONSTRAINT_VIOLATED:{constraint.arg}")
    return reasons
