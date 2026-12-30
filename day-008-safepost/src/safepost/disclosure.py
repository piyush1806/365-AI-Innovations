"""ASCI disclosure checks (India).

Rules encoded from ASCI Guidelines for Influencer Advertising in Digital
Media (2021, updated incl. Apr 2025 finance/health) as summarised in dated
secondary sources checked 2026-12-30 (see docs/architecture.md):
- any material connection (paid, free product incl. unsolicited, affiliate,
  discount, trip, barter, family/employment) needs a disclosure label,
  even for an honest review; a genuine purchase does not.
- accepted labels: Advertisement, Ad, Sponsored, Collaboration, Partnership,
  Employee, Free gift, Affiliate. #collab/#gifted/#partner/#sp do NOT count.
- label upfront and prominent: start of caption, not buried in hashtags,
  not behind "more"; platform paid tag is in addition to, not instead of.
- video on-screen duration: <=15s -> >=3s; 15s-2min -> >=1/3 of duration;
  >=2min -> whole brand segment (we require the brand-mention span).
"""
from __future__ import annotations

import re

from .models import Draft, Finding, MaterialConnection, Severity

ACCEPTED_LABELS = ["advertisement", "ad", "sponsored", "collaboration",
                   "partnership", "employee", "free gift", "affiliate"]
INVALID_LABELS = ["collab", "gifted", "partner", "sp", "spon", "thanks",
                  "ambassador", "brandpartner"]
# Caption prefix that satisfies each connection type.
RECOMMENDED = {
    MaterialConnection.PAID: "#Ad",
    MaterialConnection.BARTER: "#Ad",
    MaterialConnection.DISCOUNT: "#Ad",
    MaterialConnection.TRIP_OR_EVENT: "#Ad",
    MaterialConnection.FAMILY: "#Ad",
    MaterialConnection.FREE_PRODUCT: "#FreeGift",
    MaterialConnection.AFFILIATE: "#Affiliate",
    MaterialConnection.EMPLOYEE: "#Employee",
}
UPFRONT_CHARS = 80  # label must start within this window of the caption


def _label_regex(label: str) -> re.Pattern:
    # #Ad, Ad:, [Ad], "Sponsored" as a standalone token; avoid matching
    # inside words ("adventure" must not count as "ad").
    return re.compile(r"(?<![A-Za-z])#?" + re.escape(label).replace(r"\ ", r"[\s\-]?")
                      + r"(?![A-Za-z])", re.IGNORECASE)


def find_labels(caption: str) -> list[tuple[str, int]]:
    hits = []
    for label in ACCEPTED_LABELS:
        for m in _label_regex(label).finditer(caption):
            hits.append((label, m.start()))
    return sorted(hits, key=lambda h: h[1])


def required_overlay_seconds(duration_s: float, brand_span_s: float = 0.0) -> float:
    if duration_s <= 0:
        return 0.0
    if duration_s <= 15:
        return 3.0
    if duration_s < 120:
        return round(duration_s / 3, 1)
    return round(brand_span_s, 1)  # whole brand segment; 0 = unknown, warn


def _brand_span(draft: Draft) -> float:
    if not draft.brand_names:
        return 0.0
    names = [b.lower() for b in draft.brand_names]
    hits = [s for s in draft.segments if any(n in s.text.lower() for n in names)]
    if not hits:
        return 0.0
    return max(s.end for s in hits) - min(s.start for s in hits)


def disclosure_plan(draft: Draft) -> dict:
    needs = draft.material_connection is not MaterialConnection.NONE
    dur = draft.effective_duration
    return {
        "disclosure_required": needs,
        "recommended_caption_prefix": RECOMMENDED.get(draft.material_connection, ""),
        "required_on_screen_seconds": required_overlay_seconds(dur, _brand_span(draft)) if needs else 0.0,
        "also_set_platform_paid_label": needs,
        "duration_s": dur,
    }


def check_disclosure(draft: Draft) -> list[Finding]:
    findings: list[Finding] = []
    if draft.material_connection is MaterialConnection.NONE:
        return findings  # genuine purchase: no label needed

    caption = draft.caption or ""
    labels = find_labels(caption)
    rec = RECOMMENDED.get(draft.material_connection, "#Ad")

    if not labels:
        invalid = [w for w in INVALID_LABELS
                   if re.search(r"#" + w + r"(?![A-Za-z])", caption, re.I)]
        if invalid:
            findings.append(Finding(
                "DISC-INVALID-LABEL", Severity.BLOCKER,
                f"'#{invalid[0]}' is not an accepted ASCI disclosure label",
                evidence=f"#{invalid[0]}",
                fix=f"Replace it with {rec} at the very start of the caption. "
                    f"Accepted: Advertisement, Ad, Sponsored, Collaboration, "
                    f"Partnership, Employee, Free gift, Affiliate."))
        else:
            findings.append(Finding(
                "DISC-MISSING", Severity.BLOCKER,
                "Material connection but no disclosure label in caption",
                evidence=f"connection={draft.material_connection.value}",
                fix=f"Start the caption with '{rec} ' (honest reviews still need "
                    f"a label when anything of value changed hands)."))
    else:
        label, pos = labels[0]
        hashtags_before = caption[:pos].count("#")
        if pos > UPFRONT_CHARS or hashtags_before >= 3:
            findings.append(Finding(
                "DISC-BURIED", Severity.BLOCKER,
                "Disclosure label is buried, not upfront",
                evidence=caption[max(0, pos - 20):pos + 20],
                fix=f"Move '{rec}' to the first words of the caption, before any "
                    f"hashtag group and visible without tapping 'more'."))

    if draft.platform_paid_label and not labels:
        findings.append(Finding(
            "DISC-PLATFORM-ONLY", Severity.WARNING,
            "Platform paid tag alone is not enough",
            evidence="platform_paid_label=true, no caption label",
            fix=f"Keep the platform tag AND add '{rec}' upfront in the caption; "
                f"ASCI treats the platform tool as additional."))

    # On-screen duration for video drafts.
    dur = draft.effective_duration
    if dur > 0:
        required = required_overlay_seconds(dur, _brand_span(draft))
        if dur >= 120 and required == 0:
            findings.append(Finding(
                "DISC-OVERLAY-UNKNOWN", Severity.WARNING,
                "Long video: label must cover the whole brand segment",
                evidence=f"duration={dur:.0f}s, no brand mention timed",
                fix="Burn the label in for the entire section where the brand "
                    "is discussed; pass brand_names + transcript to verify."))
        elif draft.on_screen_label_seconds < required:
            findings.append(Finding(
                "DISC-OVERLAY-SHORT", Severity.BLOCKER,
                "On-screen disclosure label shown too briefly",
                evidence=f"shown={draft.on_screen_label_seconds:.1f}s required>={required:.1f}s",
                fix=f"Keep the label on screen for at least {required:.1f}s "
                    f"({'3s rule' if dur <= 15 else 'one-third rule' if dur < 120 else 'brand-segment rule'})."))
    return findings
