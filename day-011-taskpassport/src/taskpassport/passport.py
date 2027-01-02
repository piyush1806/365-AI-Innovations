"""Issue and verify HMAC-SHA256-signed per-task passports.

Token format: base64url(canonical_json_payload) "." base64url(hmac_sha256)

The signing secret comes from the TASKPASSPORT_SECRET environment variable
(or an explicit argument). If neither is set, an insecure development-only
fallback is used and a loud warning is logged on every use — never use it
outside local development. HMAC is a shared-secret scheme: issuer and gate
must both hold the secret, so keep the gate server-side (see README limits).
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import os
import secrets
import time
import uuid

from .errors import ExpiredError, SignatureError
from .models import Passport, ToolGrant

logger = logging.getLogger("taskpassport.passport")

ENV_SECRET = "TASKPASSPORT_SECRET"
# Insecure development-only fallback, used ONLY when no secret is configured.
_DEV_ONLY_SECRET = "insecure-dev-only-do-not-use-in-production"


def get_secret(explicit: str | None = None) -> str:
    """Resolve the signing secret; warn loudly on the dev fallback."""
    if explicit:
        return explicit
    env = os.environ.get(ENV_SECRET, "").strip()
    if env:
        return env
    logger.warning(
        "TASKPASSPORT_SECRET is not set — using the INSECURE DEV-ONLY "
        "fallback secret. Anyone can forge passports. Set %s before any "
        "real deployment.", ENV_SECRET,
    )
    return _DEV_ONLY_SECRET


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def canonical_json(payload: dict) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8")


def create_passport(
    task_text: str,
    grants: list[ToolGrant] | list[dict],
    subject: str = "agent",
    ttl_seconds: float = 3600,
    budget: int | None = None,
    now: float | None = None,
    task_id: str | None = None,
) -> Passport:
    issued = time.time() if now is None else now
    parsed = [g if isinstance(g, ToolGrant) else ToolGrant.from_dict(g) for g in grants]
    return Passport(
        task_id=task_id or uuid.uuid4().hex,
        task_text=task_text,
        subject=subject,
        issued_at=issued,
        expires_at=issued + ttl_seconds,
        grants=parsed,
        budget=budget,
        nonce=secrets.token_hex(16),
    )


def sign_passport(passport: Passport, secret: str | None = None) -> str:
    payload = canonical_json(passport.to_dict())
    sig = hmac.new(get_secret(secret).encode("utf-8"), payload, hashlib.sha256).digest()
    return f"{_b64url_encode(payload)}.{_b64url_encode(sig)}"


def issue_passport(task_text: str, grants, **kwargs) -> str:
    """Convenience: create + sign, returning the token string."""
    secret = kwargs.pop("secret", None)
    return sign_passport(create_passport(task_text, grants, **kwargs), secret=secret)


def verify_token(token: str, secret: str | None = None,
                 now: float | None = None, check_expiry: bool = True) -> Passport:
    """Verify signature (and expiry) and return the Passport.

    Raises SignatureError for malformed/tampered/wrong-key tokens and
    ExpiredError for a validly signed but expired passport.
    """
    if not token or token.count(".") != 1:
        raise SignatureError("malformed token")
    payload_b64, sig_b64 = token.split(".")
    try:
        payload = _b64url_decode(payload_b64)
        presented = _b64url_decode(sig_b64)
    except Exception as exc:  # binascii.Error / ValueError
        raise SignatureError("token is not valid base64url") from exc
    expected = hmac.new(get_secret(secret).encode("utf-8"), payload,
                        hashlib.sha256).digest()
    if not hmac.compare_digest(expected, presented):
        raise SignatureError("signature does not verify")
    try:
        passport = Passport.from_dict(json.loads(payload.decode("utf-8")))
    except Exception as exc:
        raise SignatureError("payload is not a valid passport") from exc
    current = time.time() if now is None else now
    if check_expiry and current > passport.expires_at:
        raise ExpiredError(
            f"passport {passport.task_id} expired at {passport.expires_at}")
    return passport
