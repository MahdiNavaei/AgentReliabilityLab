# Roadmap and release gates

All work is planned. Do not claim completion until tests and artifacts exist. Use one reviewable branch or PR per coherent work package; incremental changes, no force push, no duplicate agent work.

| WP | Deliverables | Acceptance / stop gates |
|---|---|---|
| 00 foundation | License, package skeleton, build/test CI, versioned docs and fixtures, ADRs; check existing ReproAgent compatibility | clean install, first tests, verified dependency provenance |
| 01 capture/validate | AgentCase mapper, one real adapter, event metadata, redaction and canonical bundles | contract tests, malformed cases fail closed, sample real or explicitly recorded mock |
| 02 replay/diff | strict local recorded replay; divergence, exhaustion, unsupported events; compare baseline and candidate | deterministic reproduction, tripwire no live fallback, diff correctness |
| 03 policy/CI | tool schema, scoped approval ordering, budget/retry policy, test fixture and CI gate | actual failing case blocks CI; missing evidence blocks; JSON/JUnit/Markdown |
| 04 workbench | local case list, timeline, detail, compare, replay and report panel | actual API/UI, real screenshots, accessible responsive workflows |
| 05 integrations | LangGraph, MCP, Ollama/OpenAI-compatible, OTLP, streaming and async where supported | conformance per adapter; tests against pinned versions; live only if available |
| 06 benchmark | versioned synthetic dataset, negative controls, paired evaluation, documented limits | measured evidence, no leakage, reproducibility from clean checkout |
| 07 publish | trusted artifacts, documentation, examples, compatibility and security review | build and install from scratch, verified CI and real UI, signed/checksummed package where possible. |

## Release gates
G0 scope/architecture and licensing; G1 schema and normalization; G2 sensitive data; G3 exact recorded replay; G4 runtime isolation where claimed; G5 policy and CI; G6 benchmark integrity; G7 UI accessibility and real end-to-end workflows; G8 packaging and install; G9 security/operational safety; G10 release notes and evidence accuracy. Each gate must have status PASS, PARTIAL, FAIL or NOT_TESTED and evidence path/commit; critical gates G1-G5/G9 cannot be PARTIAL in declared feature scope. No stable release claim with blocked must-have gates. Optional unsatisfied feature scope can be honestly deferred in release notes; no marketing claim of support.

## Definition of done
Code, tests, documentation, migration/compatibility, security checks, real user workflow, and independent review. Public version tags only after checks pass; prerelease clearly labeled. No manufactured stars, screenshots, results or customer claims. Start with one vertical workflow rather than making many surface-level integrations.
