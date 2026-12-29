# Roadmap and release gates

Distinguish planned work from completed work and do not claim completion until tests and artifacts exist. Use one reviewable branch or PR per coherent work package; incremental changes, no force push, no duplicate agent work.

| WP | Deliverables | Acceptance / stop gates |
|---|---|---|
| 00 foundation | License, package skeleton, build/test CI, versioned docs and fixtures, ADRs; check existing ReproAgent compatibility | clean install, first tests, verified dependency provenance |
| 01 capture/validate | AgentCase mapper, one real adapter, event metadata, redaction and canonical bundles | contract tests, malformed cases fail closed, sample real or explicitly recorded mock |
| 02 replay/diff | strict local recorded replay; divergence, exhaustion, unsupported events; compare baseline and candidate | deterministic reproduction, tripwire no live fallback, diff correctness |
| 03 policy/CI | tool schema, scoped approval ordering, budget/retry policy, test fixture and CI gate | actual failing case blocks CI; missing evidence blocks; JSON/JUnit/Markdown |
| 04 workbench | local case list, timeline, detail, compare, replay and report export | actual API and browser workflows, screenshots at 1440/1024/390, keyboard focus and no-overflow checks passed in CI; independent assistive-technology review remains pending |
| 05 integrations | explicit loopback OpenAI-compatible synchronous HTTP capture and caller-selected synchronous tool registry capture | local deterministic HTTP server conformance, recorded HTTP/tool order and errors, credential redaction, unsupported streaming/async/external endpoint checks, replay network tripwire; no SDK/MCP client and no real inference claim |
| 06 benchmark | versioned synthetic ordered-trace comparison dataset with equality, response divergence, and appended-event scenarios | measured per-scenario checks and elapsed times; zero network/model calls; synthetic contract conformance only, no external accuracy claim |
| 07 publish | trusted artifacts, documentation, examples, compatibility and security review | build and install from scratch, verified CI and real UI, signed/checksummed package where possible. |

## Release gates
G0 scope/architecture and licensing; G1 schema and normalization; G2 sensitive data; G3 exact recorded replay; G4 runtime isolation where claimed; G5 policy and CI; G6 benchmark integrity; G7 UI accessibility and real end-to-end workflows; G8 packaging and install; G9 security/operational safety; G10 release notes and evidence accuracy. Each gate must have status PASS, PARTIAL, FAIL or NOT_TESTED and evidence path/commit. G1-G3/G5/G9 must PASS for the explicitly declared local scope; G4 is NOT_TESTED when no sandbox is claimed. Unsupported broader features remain explicit limitations and are never included in a PASS claim. No stable release claim with blocked must-have gates. Optional unsatisfied feature scope can be honestly deferred in release notes; no marketing claim of support.

## Definition of done
Code, tests, documentation, migration/compatibility, security checks, real user workflow, and independent review. Public version tags only after checks pass; prerelease clearly labeled. No manufactured stars, screenshots, results or customer claims. Start with one vertical workflow rather than making many surface-level integrations.


## WP04 evidence

Automated workbench acceptance passed on commit `96a38b2a25bc7d28154595069f9c9ff07d36073e` in [GitHub Actions run 52531652808](https://github.com/MahdiNavaei/Karnamag/actions/runs/52531652808). The run passed the 20-test unit/API suite, CLI capture/import/validation/replay/diff, policy pass/fail report checks, and the real Chromium create/import/inspect/replay/compare/policy-export journey. It also checked hostile-looking imported text remained inert, keyboard focus and activation, and horizontal overflow at 1440, 1024, and 390 pixels. The run uploaded the `workbench-browser-evidence` artifact with the synthetic screenshots and JSON report (expires 2027-01-12). No live provider, agent, or customer data was involved.

The automated UI slice is verified. Independent assistive-technology review is still pending; do not treat that review as passed.


## WP05–06 evidence

WP05 adds two explicit boundaries: a synchronous OpenAI-compatible HTTP capture to literal loopback IP endpoints and a caller-selected synchronous tool registry invocation. CI exercises a real request/response against a deterministic local HTTP server, tool success, unknown tool and exception records, transport failure, bounded payloads, no ambient proxy use, and unsupported streaming/async/remote hosts. A replay tripwire confirms the captured case does not issue a network connection. This does not test an SDK, MCP protocol, remote provider, or real inference.

WP06 adds `arl-benchmark/0.1` with three synthetic scenarios and six expected diff-contract assertions. The report measures elapsed time and reports exact assertion outcomes, with zero network and live-model calls. It is not a model or agent accuracy benchmark.

## WP07 packaging and admission evidence

This branch adds reproducible sdist and wheel builds using the pinned setuptools backend, verifies package assets, creates an isolated virtual environment, installs the wheel without source-tree access, and runs CLI/demo/validation and package-asset smoke checks. CI emits a SHA-256 manifest with the wheel and sdist. These are CI artifacts only; no package index, tag, or release is published. The gate table in README records the exact scope and deferred evidence.

The local capture admission tests verify preflight event-count and aggregate capacity, immediate redaction of retained interaction state, and stable post-call overflow markers. Provenance source labels distinguish deterministic mock requests from caller-declared local inference; both remain unsigned recorded_mock cases because the schema carries no attestation.

### Verified WP07 run

Commit `ad86c46146d62248caf8a1e76517a84443cd9119` passed the push CI run [52541112402](https://github.com/MahdiNavaei/Karnamag/actions/runs/52541112402) and the matching draft PR run [52541122783](https://github.com/MahdiNavaei/Karnamag/actions/runs/52541122783). The run reports 35 passing unit/API/adapter/benchmark tests, CLI and policy checks, synthetic benchmark, clean wheel installation and local asset smoke tests, plus Chromium E2E/screenshots. The combined package and browser artifact is [18153680528](https://github.com/MahdiNavaei/Karnamag/actions/runs/52541112402/artifacts/18153680528), with GitHub-reported ZIP SHA-256 `c80faed8efba015dd0a060388d3bcded36f210319c03049230e73cab5f2339b1`. Its package manifest lists wheel SHA-256 `31e63e8d3dcbcca6ebd09a43b81a35f57dfe0b1e0c059349d9916911eec232b5` and sdist SHA-256 `724307f00460b0303a92c20150c8a070e0388909a08f18deec04d99af959a8c4`. Artifact retention is 14 days. This evidence is tied to that commit, not later edits.

## Scoped gate evidence

The final gate table in README marks G1–G3, G5, G8, and G9 PASS only for the implemented local recorded-interaction scope. It does not pass unsupported PII detection, agent-entrypoint replay, approval/retry/token/cost evidence, sandbox isolation, or production multitenancy. G4 remains NOT_TESTED; G0/G6/G7/G10 remain PARTIAL. The three GitHub Actions workflow dependencies are pinned to immutable commit SHAs corresponding to their v4/v5 tags. Shipped browser assets are first-party local files with no CDN or remote font imports.


## Karnamag local preview release notes

Karnamag is the current name for the repository formerly named AgentReliabilityLab. This candidate is a local preview of recorded interaction validation, redaction, deterministic policy checks, and recorded-response replay, with a local browser workbench. It includes an explicitly invoked loopback HTTP capture boundary and caller-selected registered-tool capture. These are observed boundaries, not a live-model or full-agent integration. The benchmark uses synthetic cases only. No OS sandbox, general PII detector, production multi-user isolation, independent assistive-technology review, or external accuracy evidence is included. The preview uses checksummed, unsigned packages; public availability is listed under GitHub Releases. No package index publication is implied.


### Final local-preview software checkpoint

On commit `45c531c01fc23e1c18807a70770e8e531920d39c`, [push CI #47](https://github.com/MahdiNavaei/Karnamag/actions/runs/52559729784) and [PR CI #48](https://github.com/MahdiNavaei/Karnamag/actions/runs/52559738477) both passed. The [package/browser evidence ZIP](https://github.com/MahdiNavaei/Karnamag/actions/runs/52559729784/artifacts/18161825317) has SHA-256 `68c46736a3e52d427250a8e4a5718e7229388892a7c180d66953ac8142906470`. Independent verification matched the ZIP and both package checksums, installed its wheel in a new virtual environment, ran `pip check`, generated and validated the synthetic CLI demo, and confirmed the packaged UI brand and policy report. The settled light desktop screenshot was visually reviewed. Scope remains a local preview; the package does not claim production sandboxing, general PII filtering or live-agent replay.
