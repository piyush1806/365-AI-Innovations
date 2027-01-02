"""The gate: orchestrates every check into one verdict.

Order: verify signature -> expiry -> tool grant -> resource scope ->
argument constraints -> budget -> provenance -> inspector -> risk tier.

Decision rules:
- Deterministic violations (signature, expiry, tool, resource, args,
  budget) always deny.
- Provenance: untrusted destination denies at high/critical risk, and
  routes to human approval below that.
- Inspector low similarity: needs_approval at high/critical risk, warning
  only below that (never the sole deny for a low-risk call).
- Critical risk always needs_approval, even when every check passes.
- Only allowed calls consume budget. Budget/audit state lives in this
  Gate instance, so it is single-process: run one gate per task/session,
  or put the service behind a single worker / shared store (roadmap).
"""
from __future__ import annotations

import logging
import time
from typing import Any, Callable

from .errors import ExpiredError, SignatureError
from .inspector import Inspector
from .models import RISK_TIERS, ToolCall, Verdict
from .passport import verify_token
from .policy import check_arg_constraints, check_resource, find_grant
from .provenance import ProvenanceRegistry

logger = logging.getLogger("taskpassport.gate")


class Gate:
    def __init__(self, secret: str | None = None,
                 inspector_threshold: float = 0.05,
                 destination_keys: set[str] | None = None,
                 llm_hook: Callable[[str, str], float] | None = None,
                 inspector_mode: str | None = None):
        self.secret = secret
        self.inspector = Inspector(threshold=inspector_threshold,
                                   llm_hook=llm_hook, mode=inspector_mode)
        self.provenance = ProvenanceRegistry(destination_keys=destination_keys)
        self.audit_log: list[dict[str, Any]] = []
        self._total_calls: dict[str, int] = {}        # task_id -> allowed
        self._grant_calls: dict[tuple[str, str], int] = {}

    # -- provenance intake -------------------------------------------------
    def observe_tool_output(self, text: str, trusted: bool = False,
                            source: str | None = None) -> None:
        """Register tool output. Default is untrusted — mark trusted only
        for sources you control (your own DB, a verified directory, ...)."""
        self.provenance.observe(text, trusted=trusted, source=source)

    def register_trusted_value(self, value: str) -> None:
        self.provenance.register_value(value, trusted=True)

    # -- main check ----------------------------------------------------------
    def check(self, token: str, call: ToolCall | dict,
              now: float | None = None) -> Verdict:
        if isinstance(call, dict):
            call = ToolCall.from_dict(call)
        reasons: list[str] = []
        warnings: list[str] = []
        similarity: float | None = None
        task_id: str | None = None

        def finish(decision: str) -> Verdict:
            record = {
                "timestamp": time.time(),
                "task_id": task_id,
                "tool": call.tool,
                "resource": call.resource,
                "decision": decision,
                "reasons": list(reasons),
                "warnings": list(warnings),
                "similarity": similarity,
            }
            self.audit_log.append(record)
            logger.info("verdict %s tool=%s task=%s reasons=%s",
                        decision, call.tool, task_id, reasons)
            return Verdict(decision=decision, reasons=list(reasons),
                           warnings=list(warnings), similarity=similarity,
                           task_id=task_id, tool=call.tool, audit=record)

        # 1-2. Signature + expiry
        try:
            passport = verify_token(token, secret=self.secret, now=now)
        except ExpiredError:
            reasons.append("PASSPORT_EXPIRED")
            return finish("deny")
        except SignatureError:
            reasons.append("SIGNATURE_INVALID")
            return finish("deny")
        task_id = passport.task_id

        # 3. Tool grant
        grant = find_grant(passport, call.tool)
        if grant is None:
            reasons.append("TOOL_NOT_GRANTED")
            return finish("deny")
        risk = grant.risk if grant.risk in RISK_TIERS else "critical"

        # 4. Resource scope
        if not check_resource(grant, call.resource):
            reasons.append("RESOURCE_OUT_OF_SCOPE")
            return finish("deny")

        # 5. Argument constraints (deterministic)
        arg_reasons = check_arg_constraints(grant, call)
        if arg_reasons:
            reasons.extend(arg_reasons)
            return finish("deny")

        # 6. Budget (per-grant and passport total; allowed calls only)
        if grant.max_calls is not None and \
                self._grant_calls.get((task_id, call.tool), 0) >= grant.max_calls:
            reasons.append("BUDGET_EXHAUSTED")
            return finish("deny")
        if passport.budget is not None and \
                self._total_calls.get(task_id, 0) >= passport.budget:
            reasons.append("BUDGET_EXHAUSTED")
            return finish("deny")

        # 7. Provenance of destination arguments
        flagged = self.provenance.check_call(call, passport.task_text)
        needs_approval = False
        if flagged:
            reasons.append("PROVENANCE_UNTRUSTED_DESTINATION")
            if risk in ("high", "critical"):
                return finish("deny")
            needs_approval = True

        # 8. Semantic inspector (tripwire, not judge)
        low, similarity = self.inspector.is_low(passport.task_text,
                                                call.describe())
        if low:
            if risk in ("high", "critical"):
                reasons.append("INSPECTOR_LOW_SIMILARITY")
                needs_approval = True
            else:
                warnings.append("INSPECTOR_LOW_SIMILARITY")

        # 9. Risk tier
        if risk == "critical":
            reasons.append("RISK_REQUIRES_APPROVAL")
            needs_approval = True
        elif risk == "high" and (flagged or low):
            if "RISK_REQUIRES_APPROVAL" not in reasons:
                reasons.append("RISK_REQUIRES_APPROVAL")
            needs_approval = True

        if needs_approval:
            return finish("needs_approval")

        # Allow: consume budget.
        self._total_calls[task_id] = self._total_calls.get(task_id, 0) + 1
        key = (task_id, call.tool)
        self._grant_calls[key] = self._grant_calls.get(key, 0) + 1
        return finish("allow")
