# Evaluation, testing and reproducible benchmark

The test suite should establish which claims are supported, not optimize numbers to look impressive.

## Evidence classes
- Unit/contract fixtures: parsing, invariants, redaction and deterministic replay.
- Integration fixtures: actual SDK adapter, recorded responses, async/stream and MCP tool schema; no live provider expected.
- Runtime tests: real sample agent through local workbench, API/CLI and clean install, network tripwire in recorded replay.
- Live evaluations: opt-in supported model in constrained test sandbox. Record provider, model, date, cost, environment and approvals. Do not treat fixtures as live results.

## Planned benchmark dataset
Synthetic and permissioned traces only; initial target 40-60 labeled scenarios (not yet collected), split by scenario family and version. Include wrong tool, incorrect arguments, missing evidence, unexpected retries, out-of-order events, invalid schema, redacted secret, unsafe side-effect request, approval mismatch, budget overrun, streaming cancellation, legitimate alternate trajectories and correctly controlled runs. Train/tune on dev only; hold out families on benchmark; never leak target answers or a calibration/test overlap. Publish dataset manifest, label guide, sources, version, rights and digests. Include negative controls and benign examples to measure false positives.

## Measures
| Category | Measure | Interpretation |
|---|---|---|
| Integrity | Valid/invalid acceptance, corrupt/malformed rejection | Require zero accepted deliberately invalid fixtures within defined set, not universal security. |
| Replay | Match/completion rate, mismatches found, recorded interactions consumed | Must not call actual provider/tools by default. Zero unauthorized side effects in defined tripwire scenarios. |
| Detection | Precision/recall/F1 per taxonomy and confidence interval | Report unknown and unmeasurable cases, not silent pass. |
| Candidate regression | Paired success/quality delta, p95 latency, token and cost ratios | Separate mode and model conditions, report sample counts and uncertainty. |
| Usability | Time to first valid case, accessibility tests, clean install | Measured, environment noted. |

Release-gating example: critical evidence integrity/replay safety invariants must pass every conformance case; missing required tests or no trials = INSUFFICIENT_EVIDENCE; optional judge scores never override a hard violation. Paired bootstrapping with fixed seed and thresholds declared before benchmark. Compare same tasks and environment, show raw denominators. Do not assert “zero regressions” beyond measured scope.

## CI artifacts
Commit SHA; test runner/version; dependency lock digest; test counts and failure summary; machine-readable evidence report, JUnit; checksums; screenshots of real UI. Include a clean reproduction command only after it exists and has passed. Keep flaky jobs visible; rerun targeted failures with explanation, not to manufacture a green badge.
