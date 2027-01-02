"""Typed errors for TaskPassport. Core is stdlib-only."""


class TaskPassportError(Exception):
    """Base error."""


class SignatureError(TaskPassportError):
    """Token is malformed or its HMAC does not verify."""


class ExpiredError(TaskPassportError):
    """Passport signature is valid but it has expired."""


class PolicyError(TaskPassportError):
    """A grant/policy definition is invalid (fail closed)."""
