# TaskPassport — architecture

Day 11 of 365 AI Innovations (2 Jan 2027).

## Problem

Agent/MCP authorisation is usually decided when a token is issued: these
tools, for this client, until expiry. The user's actual task — "email the Q3
report to finance@acme.com" — is never part of the decision. That leaves
**in-scope misuse** wide open: an allowed tool, called with plausible
wording, but with a destination, amount or path that came from untrusted
content the agent read (a web page, a document, another tool's output)
rather than from the user. Prompt injection does not need a forbidden tool;
it needs one allowed tool and one redirected argument.

## Users

- Developers building MCP servers / agent runtimes who need an embeddable
  authorisation gate in front of tool dispatch.
- Teams running internal agents over email, files, payments or ticketing,
  where "which destination, how much, how often" matters more than "which
  tool".
- Platform/security engineers who want deterministic, auditable decisions
  with a human-approval lane for high-risk calls.

## Existing limits

- **arXiv:2612.03586 (2 Dec 2026, Amure & Sanni)** demonstrates the gap
  directly: MCP authorisation at token issuance never sees the user task,
  and a signed per-task passport plus inspector cuts in-scope misuse
  (<https://www.alphaxiv.org/abs/2612.03586v1>). It is research, not a
  drop-in library.
- **GUARDS.md v1.6.2 (1 Jan 2027)** specifies deny-paths and redaction for
  coding agents, but not per-task argument scope or destination provenance
  (<https://www.guards.md/blog/announcing-guards-md/>).
- Generic MCP gateways/proxies enforce tool allowlists and rate limits.
  They do not check whether a destination argument originated with the
  user or with untrusted tool output, and they do not bind scope to one
  task with an expiry and a call budget.

## Unique value

TaskPassport is the missing middle layer: small enough to embed
(stdlib-only core), deterministic where it matters, and honest about where
it is heuristic.

1. **Intent-bound scope** — the passport carries the task text and a narrow
   grant set, signed and expiring, instead of a broad standing token.
2. **Argument-level policy** — allowlists, patterns, prefixes, caps and
   forbidden substrings per argument, failing closed.
3. **Destination provenance** — taint tracking from untrusted tool output
   to destination arguments; the check a tool allowlist cannot express.
4. **Graduated response** — deny / needs_approval / allow-with-warning by
   risk tier, instead of a binary that forces over- or under-blocking.
5. **Auditability** — every verdict has machine-readable reason codes and
   an audit record; no model is needed for the deterministic path.

## Data flow

```mermaid
sequenceDiagram
    participant U as User
    participant I as Issuer (your app)
    participant A as Agent / MCP client
    participant G as TaskPassport Gate
    participant T as Tools
    U->>I: task text
    I->>I: derive grants (caller policy), sign passport
    I->>A: task + passport token
    A->>T: read tools (web, docs, ...)
    T-->>G: observe_tool_output(text, trusted=False)
    A->>G: check(token, proposed call)
    G->>G: signature → expiry → grant → resource → args
    G->>G: budget → provenance → inspector → risk tier
    alt allow
        G-->>A: allow (budget consumed)
        A->>T: execute call
    else needs_approval
        G-->>U: approval request (your UI)
    else deny
        G-->>A: deny + reason codes
    end
```

ASCII equivalent: issuer signs a per-task passport; the agent proposes
calls; the gate verifies signature/expiry, grant, resource and argument
scope, budget, destination provenance against observed tool output, and a
lexical task/call similarity tripwire, then applies the risk tier to return
allow, deny or needs_approval, appending an audit record either way.

## Stack justification

- **Python ≥3.10, stdlib-only core** — embeddable in any agent runtime,
  no dependency or key needed for the deterministic path, tests run
  offline. `hmac`/`hashlib` for signing, `fnmatch`/`re` for scope,
  dataclasses for models.
- **FastAPI (optional)** — the same gate as a service for non-Python
  callers; kept out of the core so importing the library stays light.
- **HMAC-SHA256 over canonical JSON** — simple, auditable token format
  (`base64url(payload).base64url(signature)`), constant-time comparison.
  Asymmetric signing is a roadmap item, not a v1 requirement, because the
  gate is expected to run server-side next to the issuer.
- **Lexical inspector by default** — zero cost, zero latency surprises,
  deterministic in tests; an LLM hook is opt-in and caller-supplied, so
  no vendor key is baked in.

## Agentic workflow fit

- One passport per task (or sub-task), short TTL, narrow grants: the
  agent's authority shrinks to the job, and expires with it.
- The gate sits at tool dispatch — the one choke point every MCP/agent
  framework has — so integration is a wrapper, not a rewrite.
- `needs_approval` maps to human-in-the-loop UIs; reason codes map to
  agent-visible feedback ("destination not in task scope") that lets a
  well-behaved agent self-correct instead of retrying blindly.
- Budgets cap loop/runaway behaviour per grant and per task.
- Provenance intake (`observe_tool_output`) mirrors how agents actually
  consume untrusted content: everything read is untrusted by default,
  trusted sources are an explicit caller decision.

## Security and privacy

- Secret from `TASKPASSPORT_SECRET` only; no hardcoded credentials. The
  dev-only fallback is loudly logged and labelled insecure.
- Fail closed: unknown constraint kinds, missing constrained arguments,
  unknown risk tiers (treated as critical), malformed tokens.
- The passport contains the task text — treat tokens as sensitive,
  keep TTLs short, and do not log tokens. Audit records store tool,
  resource, decision and reason codes, not argument values.
- No network calls in the core; the optional LLM hook is caller code.
- Limits (stated plainly): HMAC is a shared secret; provenance is value
  matching, not full dataflow; the inspector is lexical; state is
  single-process; policy derivation is the caller's responsibility.
  See README "Security model and honest limits".

## Scalability and cost

- A check is a few hash/regex/set operations: microseconds, no model
  call on the default path, so cost per check is effectively zero and
  throughput is bounded by your dispatch layer, not the gate.
- The API service is stateless per request except for gate state
  (budget/provenance/audit); run a single worker until the shared-store
  roadmap item lands, or shard gates by task/session.
- Memory grows with observed tool output and audit length; callers
  running long sessions should rotate gates per task (the natural unit)
  and ship audit records to their own log pipeline.

## Roadmap

Ed25519 signing + revocation, shared budget/audit store, grant templates
and reviewed planner-to-passport derivation, richer provenance
(normalisation, redirect resolution), MCP middleware adapter, and
OpenTelemetry audit export.
