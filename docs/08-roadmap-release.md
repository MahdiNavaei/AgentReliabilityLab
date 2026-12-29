# Roadmap and release gates

All work is planned. Do not claim completion until tests and artifacts exist. Use one reviewable branch or PR per coherent work package; incremental changes, no force push, no duplicate agent work.

| WP | Deliverables | Acceptance / stop gates |
|---|---|---|
| 00 foundation | License, package skeleton, build/test CI, versioned docs and fixtures, ADRs; check existing ReproAgent compatibility | clean install, first tests, verified dependency provenance |
| 01 capture/validate | AgentCase mapper, one real adapter, event metadata, redaction and canonical bundles | contract tests, malformed cases fail closed, sample real or explicitly recorded mock |
| 02 replay/diff | strict local recorded replay; divergence, exhaustion, unsupported events; compare baseline and candidate | deterministic reproduction, tripwire no live fallback, diff correctness |
| 03 policy/CI | tool schema, scoped approval ordering, budget/retry policy, test fixture and CI gate | actual failing case blocks CI; missing evidence blocks; JSON/JUnit/Markdown |
| 04 workbench | local case list, timeline, detail, compare, replay and report export | actual API and browser workflows, screenshots at 1440/1024/390, keyboard focus and no-overflow checks passed in CI; independent assistive-technology review remains pending |
| 05 integrations | LangGraph, MCP, Ollama/OpenAI-compatible, OTLP, streaming and async where supported | conformance per adapter; tests against pinned versions; live only if available |
| 06 benchmark | versioned synthetic dataset, negative controls, paired evaluation, documented limits | measured evidence, no leakage, reproducibility from clean checkout |
| 07 publish | trusted artifacts, documentation, examples, compatibility and security review | build and install from scratch, verified CI and real UI, signed/checksummed package where possible. |

## Release gates
G0 scope/architecture and licensing; G1 schema and normalization; G2 sensitive data; G3 exact recorded replay; G4 runtime isolation where claimed; G5 policy and CI; G6 benchmark integrity; G7 UI accessibility and real end-to-end workflows; G8 packaging and install; G9 security/operational safety; G10 release notes and evidence accuracy. Each gate must have status PASS, PARTIAL, FAIL or NOT_TESTED and evidence path/commit; critical gates G1-G5/G9 cannot be PARTIAL in declared feature scope. No stable release claim with blocked must-have gates. Optional unsatisfied feature scope can be honestly deferred in release notes; no marketing claim of support.

## Definition of done
Code, tests, documentation, migration/compatibility, security checks, real user workflow, and independent review. Public version tags only after checks pass; prerelease clearly labeled. No manufactured stars, screenshots, results or customer claims. Start with one vertical workflow rather than making many surface-level integrations.


## WP04 evidence

Automated workbench acceptance passed on commit `96a38b2a25bc7d28154595069f9c9ff07d36073e` in [GitHub Actions run 52531652808](https://github.com/MahdiNavaei/AgentReliabilityLab/actions/runs/52531652808). The run passed the 20-test unit/API suite, CLI capture/import/validation/replay/diff, policy pass/fail report checks, and the real Chromium create/import/inspect/replay/compare/policy-export journey. It also checked hostile-looking imported text remained inert, keyboard focus and activation, and horizontal overflow at 1440, 1024, and 390 pixels. The run uploaded the `workbench-browser-evidence` artifact with the synthetic screenshots and JSON report (expires 2027-01-12). No live provider, agent, or customer data was involved.

The automated UI slice is verified. Independent assistive-technology review is still pending; do not treat that review as passed.
