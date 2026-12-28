# 365 AI Innovations — One Working Project a Day

Building one meaningful, working, productizable AI solution every day toward 365 innovations: research → architect → code → test → publish. Each project is repo-ready with tests, docs, Docker and an offline demo. No fabricated test results.

## Projects

| Day | Date | Project | What it does |
|---|---|---|---|
| 1 | 2026-12-23 | [AgentSpend Guard](day-001-agentspend-guard/) | Pre-dispatch budget reservations for AI agents — reserve estimated cost, dispatch only if it fits one shared pool (parent + children + paid tools), commit actuals / release on error. 11 tests passed. |
| 2 | 2026-12-24 | [CiteGate](day-002-citegate/) | Runtime citation verification for RAG answers — checks every factual sentence against the chunks it actually cites, returns pass/warn/block plus a repaired answer. 29 tests + 3 doctests passed. |
| 3 | 2026-12-25 | [QueryGate](day-003-querygate/) | Pre-execution guardrail for data-agent / text-to-SQL — policy, tenant/PII checks, join fan-out (multiplicity) detection and cost estimation before SQL touches the database, with a safe LIMIT rewrite. 45 tests passed. |

| 4 | 2026-12-26 | [ReelCut](day-004-reelcut/) | Local-first talking-head reel editor — filler/silence cut + animated word-by-word captions + 9:16 reframe in one command, Hindi/Hinglish aware. Free alternative to Descript/Submagic/CapCut Pro; no uploads, no credits. 35 tests passed incl. real FFmpeg render. |
| 5 | 2026-12-27 | [ClearTake](day-005-cleartake/) | Local voice cleanup + platform loudness — diagnose, strength-blended denoise, -14/-16 LUFS presets, video-in/video-out and batch. Free alternative to Adobe Podcast Enhance; no uploads, no credits. 14 tests passed incl. real FFmpeg MP4 remux. |
| 6 | 2026-12-28 | [HookFrame](day-006-hookframe/) | Real-frame thumbnails — scored frames from your own video + hooks mined from the transcript (Hindi/Hinglish aware, title-duplication penalised) + 3 audited A/B variants and a 9:16 cover. No synthetic face, no credits. 10 tests passed incl. real FFmpeg video path. |

## Layout

Each `day-XXX-<slug>/` folder is a self-contained project: README, `docs/architecture.md`, source, tests, examples, `pyproject.toml`, `.env.example`, Dockerfile and MIT licence. Start with that project's README.

Author: Piyush Saluja ([@piyush1806](https://github.com/piyush1806))
