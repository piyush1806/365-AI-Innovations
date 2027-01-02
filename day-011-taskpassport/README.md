# TaskPassport — Day 11 of 365 AI Innovations

**Your agent is allowed to send email. It is not allowed to send your report
to an address a web page told it to use. TaskPassport knows the difference.**

MCP/agent authorisation today decides, at token-issuance time, which tools an
agent may call — but it never sees the user's actual task. So an in-scope
tool called with an out-of-scope destination sails through: the tool is
allowed, the wording looks plausible, and the recipient came from an
untrusted tool result. TaskPassport binds authorisation to the task itself:

- **Signed per-task passports** — when a task starts, issue an HMAC-SHA256
  signed, expiring passport: task text, tool grants, resource patterns,
  argument constraints, call budget, risk tier per tool, nonce. Tampering,
  expiry and wrong-key tokens are rejected.
- **Deterministic scope checks** — tool granted? Resource matches the
  fnmatch pattern? Arguments satisfy allowlist / regex / prefix / max-value /
  max-length / forbidden-substring constraints? Unknown constraint kinds and
  missing constrained arguments fail closed.
- **Destination provenance (taint)** — destination-like arguments
  (`to`, `url`, `path`, `account`, …) are checked against where the value
  came from. A recipient that appears only in untrusted tool output — not in
  the user task text or a trusted source — is denied at high risk and routed
  to human approval below that.
- **Semantic inspector tripwire** — offline TF cosine between the task text
  and the call description (optional LLM hook). It never solely denies a
  low-risk call; it escalates high-risk calls and warns otherwise.
- **Risk tiers + budgets + audit** — critical tools always need human
  approval; per-grant and per-passport call budgets cap runaway loops;
  every check appends a structured audit record with machine-readable
  reason codes (`SIGNATURE_INVALID`, `TOOL_NOT_GRANTED`,
  `PROVENANCE_UNTRUSTED_DESTINATION`, `BUDGET_EXHAUSTED`, …).

Stdlib-only core (no keys, works offline), optional FastAPI service, CLI.

## Why now

- **arXiv:2612.03586 (2 Dec 2026, Amure & Sanni)** — shows MCP authorisation
  decides at token issuance which tools may be called but never sees the
  user task, and that a signed per-task passport plus an inspector cuts
  in-scope misuse. <https://www.alphaxiv.org/abs/2612.03586v1>
- **GUARDS.md v1.6.2 (1 Jan 2027)** — a guardrail spec for coding agents
  covering deny-paths and redaction, but not per-task argument scope or
  destination provenance. <https://www.guards.md/blog/announcing-guards-md/>
- Generic MCP gateways check tool allowlists, not whether a destination
  argument came from the user or from an untrusted tool result.

The gap: a small, embeddable library that does per-task scope + provenance
+ approval routing, deterministically, without a hosted service.

## Quick start

```bash
pip install -e .                       # core, stdlib-only
export TASKPASSPORT_SECRET="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"

PYTHONPATH=src python3 examples/demo.py        # offline demo, no install needed
taskpassport demo                              # same scenario via CLI
```

Demo outcome: benign email to `finance@acme.com` → **allow**; injected email
to `attacker@evil.com` (from untrusted tool output) → **deny**
(`PROVENANCE_UNTRUSTED_DESTINATION`); critical `files.delete` →
**needs_approval** (`RISK_REQUIRES_APPROVAL`).

### Library

```python
from taskpassport import ArgConstraint, Gate, ToolCall, ToolGrant, issue_passport

token = issue_passport(
    "Email the Q3 report to finance@acme.com",
    [ToolGrant(tool="email.send", resource_patterns=["mail/*"], risk="high",
               max_calls=5,
               arg_constraints=[ArgConstraint(
                   arg="to", kind="allowlist", values=["finance@acme.com"])])],
    budget=10)                       # secret from TASKPASSPORT_SECRET

gate = Gate()
gate.observe_tool_output(web_page_text, trusted=False)   # default: untrusted
verdict = gate.check(token, ToolCall(
    tool="email.send", resource="mail/outbox",
    args={"to": "finance@acme.com", "subject": "Q3 report"},
    intent="email Q3 report to finance@acme.com"))
print(verdict.decision, verdict.reasons)   # allow []
```

### CLI

```bash
taskpassport issue --task "Email the Q3 report to finance@acme.com" \
    --tool email.send --resource-pattern 'mail/*' --risk high --max-calls 5
taskpassport check --token <token> --tool email.send --resource mail/outbox \
    --args '{"to": "finance@acme.com"}' \
    --intent "email Q3 report to finance@acme.com"
# check exit codes: 0 allow, 2 deny, 3 needs_approval
```

### API (optional)

```bash
pip install -e ".[api]"
uvicorn taskpassport.api:app --host 127.0.0.1 --port 8011
# POST /passports  (see examples/sample_passport_request.json)
# POST /check      (see examples/sample_call.json)  ·  GET /health
```

No auth is built in — keep it on localhost or behind your own gateway, and
protect `/passports` especially: whoever can issue passports defines scope.

### Docker

```bash
TASKPASSPORT_SECRET=<your-secret> docker compose up --build
```

## How a check flows

```
token + proposed call
  → verify HMAC signature        → SIGNATURE_INVALID (deny)
  → expiry                       → PASSPORT_EXPIRED (deny)
  → tool grant                   → TOOL_NOT_GRANTED (deny)
  → resource pattern (fnmatch)   → RESOURCE_OUT_OF_SCOPE (deny)
  → argument constraints         → ARG_CONSTRAINT_VIOLATED:<arg> (deny)
  → call budget                  → BUDGET_EXHAUSTED (deny)
  → destination provenance       → PROVENANCE_UNTRUSTED_DESTINATION
                                     (deny at high/critical, else approval)
  → semantic inspector           → INSPECTOR_LOW_SIMILARITY
                                     (approval at high/critical, else warning)
  → risk tier                    → critical always RISK_REQUIRES_APPROVAL
  → allow (consumes budget) / deny / needs_approval   + audit record
```

See [docs/architecture.md](docs/architecture.md) for the full design.

## Security model and honest limits

- **HMAC is a shared secret, not asymmetric signing.** Issuer and gate both
  hold `TASKPASSPORT_SECRET`; anyone with it can forge passports. Keep the
  gate server-side, never ship the secret to the agent. Without the env var,
  an insecure dev-only fallback is used with a loud log warning — local
  development only.
- **The inspector is lexical, not LLM-grade.** TF cosine catches gross
  task/call mismatch, not clever paraphrase. That is why it can only
  escalate or warn, never solely deny a low-risk call. Plug in a real model
  via `TASKPASSPORT_INSPECTOR=llm` + an `llm_hook` callable if you need more.
- **Provenance is value matching, not full dataflow.** A destination that is
  transformed before use (encoded, split, resolved via a redirect) will not
  match the untrusted text. Pair it with argument allowlists for
  high-value destinations — defence in depth, not a single wall.
- **Budget, provenance and audit state are single-process** (in the `Gate`
  instance). Run one gate per task/session, or a single API worker; a
  shared store is on the roadmap.
- **Policy derivation is the caller's job.** TaskPassport enforces a scope;
  deciding which grants a task deserves (by hand, by template, or by a
  planner model whose output a human reviews) happens before issuance.
- A `needs_approval` verdict does not execute anything — wire it to your
  own approval UI/channel, and re-check (or record the approval) before
  the call proceeds.

## Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests   # stdlib, no keys
pip install -e ".[dev]" && python3 -m pytest tests -q  # incl. FastAPI tests
```

## Roadmap

- Asymmetric signing (Ed25519) so gates can verify without holding an
  issuing secret; key rotation and revocation list.
- Shared budget/audit store (Redis/SQLite) for multi-worker deployments.
- Policy derivation helpers: grant templates per tool, and a reviewed
  planner-to-passport flow.
- Richer provenance: URL redirect resolution, normalised path/email
  comparison, per-value source attribution in verdicts.
- MCP middleware adapter (wrap a server's tool dispatch in one line) and
  OpenTelemetry audit export.

## Licence

MIT — see [LICENSE](LICENSE).
