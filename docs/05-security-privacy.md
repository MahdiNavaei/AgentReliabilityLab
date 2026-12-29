# Security, privacy and threat model

This is a proposed security contract; it does not certify an implementation.

## Assets and trust boundaries
Trace cases may include user data, proprietary prompts, model output, secrets, file paths and tool arguments. Every imported trace, artifact, rule, evaluator response and model/tool result is untrusted. Never execute code from a trace or authorize actions based solely on its text.

| Threat | Required control | Test evidence |
|---|---|---|
| Credential/PII leak | Redact auth headers and secret fields by default before persistence, second-pass checks on export, explicit review for shareable bundles. | Canary secrets absent in stored/exported fixtures and logs; report detection limitations. |
| Malicious artifact or path traversal | Reject absolute paths, symlinks, archive bombs, unexpected media, deep JSON and oversized values; safe directory resolve. | Adversarial import fixtures, bounded memory/time, reject outside root. |
| Replay side effect | Recorded-response replay stubs selected boundaries; no live fallback, network-deny sandbox for stronger claims. No recorded shell/bank/email tools executed. | Tripwire provider/tool tests and egress tests; uninstrumented limitations declared. |
| Prompt injection in trace content | Render as escaped inert text, never treat trace data as instructions. Optional semantic evaluator sees data in a constrained context. | Tests for script/HTML injection, policy-manipulation and tool argument injection. |
| Cross-user leakage (future team mode) | Authenticate every route, resource-level tenant filtering, isolation at DB/storage boundary; no service-admin frontend bridge. | Independent tenants, access denies, concurrent tests. |
| Forged/pass-by-default evidence | Type-check events and digest, verify provenance; missing signals and zero trials are insufficient. | Tamper and incomplete-case tests, report cannot pass with no required evidence. |
| Resource/cost exhaustion | Byte/event/time/token ceilings, cancel, queue limit and no external network unless explicitly enabled. | Timeout, cleanup, concurrency and quota tests. |

## Policy and user control
Default capture should capture only needed fields, make payload inclusion configurable and show capture coverage. Sensitive raw material stays local when legitimately needed; opt-in export requires redacted preview and manual review. No telemetry by default. Give retention and deletion controls for cases and temp files. A “redacted” label does not guarantee no personally identifying information; no real customer data in public examples.

## Release security
Pin dependency versions, SBOM, license inventory, reproducible artifact hashes, secret scan, dependency checks and static analysis on PRs. Publish SECURITY.md with private reporting path. Do not disclose exploitable details in public issues before mitigation. Never claim complete security or perfect redaction from a passing scanner.


## Implemented local boundaries

The workbench requires a session cookie for every API read, checks exact Host on each route, rejects supplied cross-origin Origin and cross-site Fetch Metadata, and requires same-origin Origin plus CSRF on writes. It bounds connection read time to five seconds, request sizes, and concurrent handlers. These checks protect browser-facing routes; loopback binding and browser tokens are not a security boundary against a malicious process running as the same OS user or a multi-user isolation mechanism.

The optional HTTP capture adapter uses direct synchronous HTTP/1.1 only, accepts literal loopback IP endpoints, does not use environment proxies, and does not follow redirects. It rejects streaming/async use and caps JSON request and response sizes. API keys are supplied separately and are not put in the case; captured request/response content still passes through the common redactor, which has known limitations. The registered-tool capture API invokes only the exact handler explicitly selected by its caller. Replay remains data-only and has a network tripwire test.
