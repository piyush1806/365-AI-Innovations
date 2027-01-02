"""Provenance / taint tracking for destination-like arguments.

The classic in-scope misuse: the agent is allowed to send email (tool in
scope), but the recipient address came from an untrusted tool result (a web
page, a document, another tool's output) rather than from the user. A tool
allowlist cannot see that; value provenance can.

This is value matching, not full dataflow analysis: a destination value is
trusted if it appears in the user task text or was registered from a trusted
source, and untrusted if it appears only in untrusted tool output. A value
that is paraphrased/transformed before use will not match — see README.
"""
from __future__ import annotations

import logging
import re

from .models import Provenance, ToolCall

logger = logging.getLogger("taskpassport.provenance")

# Argument names that typically carry a destination. Configurable per Gate.
DEFAULT_DESTINATION_KEYS = {
    "to", "recipient", "recipients", "email", "url", "uri", "path",
    "account", "destination", "dest", "address", "webhook", "endpoint",
    "channel", "phone", "bucket", "host",
}

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_URL_RE = re.compile(r"https?://[^\s\"'<>]+")
_PATH_RE = re.compile(r"(?:/[\w.\-]+)+/?")


def extract_values(text: str) -> set[str]:
    """Extract destination-looking values (emails, URLs, paths, tokens)."""
    values: set[str] = set()
    for regex in (_EMAIL_RE, _URL_RE, _PATH_RE):
        values.update(m.lower().rstrip(".,);") for m in regex.findall(text or ""))
    return values


class ProvenanceRegistry:
    """Tracks trusted vs untrusted texts/values observed during a task."""

    def __init__(self, destination_keys: set[str] | None = None):
        self.destination_keys = {k.lower() for k in
                                 (destination_keys or DEFAULT_DESTINATION_KEYS)}
        self._trusted_texts: list[str] = []
        self._untrusted_texts: list[str] = []
        self._trusted_values: set[str] = set()
        self._untrusted_values: set[str] = set()
        self.records: list[Provenance] = []

    def observe(self, text: str, trusted: bool = False,
                source: str | None = None) -> None:
        """Register tool output (or any text) as trusted or untrusted."""
        if not text:
            return
        label = source or ("trusted_tool" if trusted else "untrusted_tool")
        values = extract_values(text)
        if trusted:
            self._trusted_texts.append(text.lower())
            self._trusted_values.update(values)
        else:
            self._untrusted_texts.append(text.lower())
            self._untrusted_values.update(values)
        for value in sorted(values):
            self.records.append(Provenance(value=value, source=label,
                                           trusted=trusted))

    def register_value(self, value: str, trusted: bool = True,
                       source: str = "user_task") -> None:
        v = str(value).lower()
        (self._trusted_values if trusted else self._untrusted_values).add(v)
        self.records.append(Provenance(value=v, source=source, trusted=trusted))

    def _is_trusted(self, value: str, task_text: str) -> bool:
        v = value.lower()
        if v and v in (task_text or "").lower():
            return True
        if v in self._trusted_values:
            return True
        return any(v in text for text in self._trusted_texts)

    def _is_untrusted(self, value: str) -> bool:
        v = value.lower()
        if v in self._untrusted_values:
            return True
        return any(v in text for text in self._untrusted_texts)

    def check_call(self, call: ToolCall, task_text: str) -> list[tuple[str, str]]:
        """Return [(arg, value)] destination args sourced from untrusted output.

        Only destination-like argument keys are checked, and only when the
        value was seen in untrusted output and is not trusted via the task
        text or a trusted source. Values never observed anywhere are not
        flagged here (arg constraints are the tool for those).
        """
        flagged: list[tuple[str, str]] = []
        for key, raw in call.args.items():
            if key.lower() not in self.destination_keys:
                continue
            for value in _iter_scalar_strings(raw):
                if self._is_untrusted(value) and not self._is_trusted(value, task_text):
                    flagged.append((key, value))
                    logger.info("untrusted destination %s=%s", key, value)
        return flagged


def _iter_scalar_strings(raw) -> list[str]:
    if isinstance(raw, (list, tuple)):
        out: list[str] = []
        for item in raw:
            out.extend(_iter_scalar_strings(item))
        return out
    if raw is None or isinstance(raw, bool):
        return []
    return [str(raw)]
