"""Audit orchestration: transparent scoring, verdict, corrected caption."""
from __future__ import annotations

import logging
import re

from .claims import check_claims
from .disclosure import check_disclosure, disclosure_plan, find_labels, RECOMMENDED
from .language import check_language
from .models import AuditResult, Draft, MaterialConnection, Severity

log = logging.getLogger("safepost")

DEDUCTIONS = {Severity.BLOCKER: 25, Severity.WARNING: 10, Severity.INFO: 3}
# Repeated same-rule findings (e.g. 6 swear words) should not zero the score.
MAX_PER_RULE = 40


def corrected_caption(draft: Draft) -> str:
    caption = (draft.caption or "").strip()
    if draft.material_connection is MaterialConnection.NONE:
        return caption
    if find_labels(caption) and find_labels(caption)[0][1] <= 80:
        return caption  # already upfront
    # Strip a buried/invalid label token, then prefix the right one.
    caption = re.sub(r"#(collab|gifted|partner|spon|sp)\b\s*", "", caption, flags=re.I)
    for label in ("advertisement", "sponsored", "collaboration", "partnership",
                  "employee", "affiliate", "ad"):
        caption = re.sub(r"(?<![A-Za-z])#?" + label + r"(?![A-Za-z])\s*",
                         "", caption, count=1, flags=re.I)
    prefix = RECOMMENDED.get(draft.material_connection, "#Ad")
    return f"{prefix} {caption}".strip()


def audit(draft: Draft) -> AuditResult:
    findings = []
    findings += check_disclosure(draft)
    findings += check_claims(draft)
    lang_findings, bleeps = check_language(draft)
    findings += lang_findings

    per_rule: dict[str, int] = {}
    total = 0
    for f in findings:
        d = min(DEDUCTIONS[f.severity], MAX_PER_RULE - per_rule.get(f.rule_id, 0))
        d = max(d, 0)
        per_rule[f.rule_id] = per_rule.get(f.rule_id, 0) + d
        total += d
    score = max(0, 100 - total)

    if any(f.severity is Severity.BLOCKER for f in findings):
        verdict = "hold" if score < 50 else "fix_first"
    elif findings:
        verdict = "fix_first"
    else:
        verdict = "publish"

    order = {Severity.BLOCKER: 0, Severity.WARNING: 1, Severity.INFO: 2}
    findings.sort(key=lambda f: (order[f.severity], f.start if f.start is not None else -1))
    log.info("audit score=%s verdict=%s findings=%s", score, verdict, len(findings))
    return AuditResult(score=score, verdict=verdict, findings=findings,
                       disclosure_plan=disclosure_plan(draft),
                       bleep_ranges=bleeps,
                       corrected_caption=corrected_caption(draft))


def render_markdown(result: AuditResult) -> str:
    lines = [f"# SafePost audit — {result.score}/100 · verdict: {result.verdict}", ""]
    plan = result.disclosure_plan
    if plan["disclosure_required"]:
        lines.append(f"Disclosure: prefix caption with "
                     f"`{plan['recommended_caption_prefix']}`, keep label on "
                     f"screen ≥ {plan['required_on_screen_seconds']}s, also set "
                     f"the platform paid label.")
    if result.corrected_caption:
        lines += ["", f"Corrected caption: `{result.corrected_caption}`"]
    if result.bleep_ranges:
        lines += ["", "Bleep/cut ranges: " + ", ".join(
            f"{b['start']:.1f}–{b['end']:.1f}s ({b['word']})"
            for b in result.bleep_ranges)]
    lines.append("")
    for f in result.findings:
        when = f" @ {f.start:.1f}s" if f.start is not None else ""
        lines.append(f"- **[{f.severity.value}] {f.title}**{when} "
                     f"— evidence: `{f.evidence}` · fix: {f.fix}")
    if not result.findings:
        lines.append("No findings. Ship it.")
    lines += ["", f"_{result.disclaimer}_"]
    return "\n".join(lines)
