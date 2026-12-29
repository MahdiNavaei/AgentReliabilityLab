# Product requirements: AgentReliabilityLab

**Version:** 0.1 design · **Date:** 2026-12-29 · **Implementation:** planned

## Problem and audience
Software engineers, AI platform engineers, researchers, SRE/QA and security reviewers need reliable ways to inspect tool-using AI agents. Failures are nondeterministic, costly to reproduce and may have irreversible side effects. Typical questions: What changed? Which tool call diverged? Did it respect human approval and resource constraints? Can we prove the regression without paying for live calls?

## Concrete user journeys
| Persona | Journey | Acceptance evidence |
|---|---|---|
| Developer | Capture a failed local agent execution, import its trace, identify first divergence and reproduce it. | Valid trace hash, offline replay transcript, deterministic comparison and explicit missing interaction handling. |
| Platform engineer | Compare baseline/candidate versions and use CI to make a quality decision. | Machine-readable verdict, linked evidence, independently repeatable CI gate. |
| Security/QA | Verify tool contract, permissions, PII handling, approval and side-effect boundaries. | Deterministic findings tied to event IDs, an explicit unknown/blocked result for unsupported observations. |
| Researcher | Run reproducible evaluation across tasks, models and versions. | Manifest-bound datasets, seeds, environment metadata, confidence intervals, no overclaimed generality. |

## Must-have (MVP)
- Import and generate versioned AgentCase-compatible records (adapter, not an assumed existing integration).
- Validate schema, event relationships, bounded payload sizes and artifact hashes.
- Local trace browser: timeline, details, search, agent/tool/model filter, and baseline-candidate diff.
- Explicit offline replay: captured output substitutions only at instrumented boundaries; mismatch/exhaustion/unconsumed interactions fail closed.
- Rules for tool schema/ordering, required approvals, unexpected tool use, budget and retry signals. Findings are signals, not proof of malicious intent.
- Portable redacted export and reproducible pytest/CI evidence; no mandatory external account or paid API.
- CLI, installable local workbench, sample trace, real integration example, documented limitations.

## Next milestones
Framework adapters (OpenAI Python SDK and compatible endpoints; LangGraph and MCP), async/stream events, counterfactual branches in isolated sandboxes, paired benchmark with per-slice thresholds, signed release evidence, optional local-hosted team workspace. Provider availability and licensing must be independently confirmed.

## Non-goals
Not a new general agent framework, not model training, not a tracing monopoly, not automatic penetration testing against third parties, not unrestricted replay of shell/network/financial actions, not a replacement for human approvals. No promise of global deterministic replay without accounting for uninstrumented state.

## Core success metrics
- Fixture validation and replay safety: no silent live fallback, no invalid record accepted as a completed replay.
- Data quality: explicit observed/unknown, completeness report, per-event provenance.
- Developer usability: first successful local demo in a documented small number of steps. Measure time, do not claim a target achieved.
- Adoption: real installs, issues, independent reproduction, downloads, contributors, external integrations. Stars alone are not user success.
