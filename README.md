# Karnamag

**AI Agent Replay & Regression Testing**

Local-first foundations for validating and replaying recorded AI agent interactions without repeating real-world side effects.

Karnamag (کارنامگ) draws its name from Middle Persian for a record of deeds. Formerly AgentReliabilityLab, the project retains the `arl` command, Python import and versioned case/policy schemas for backwards compatibility.

> **Scope: v0.1 local preview, not production-ready.** This version includes a local browser workbench, an opt-in loopback OpenAI-compatible HTTP capture boundary, explicit registered-tool capture, and a synthetic contract benchmark. It does not perform real model inference, connect to remote providers, run an agent, or provide a sandbox.

**[Why Karnamag?](docs/why-karnamag.md)** When to choose recorded-only replay, what it proves, and how it complements other agent evaluation and tracing tools.

## 70-second annotated runtime walkthrough

[![Karnamag recorded-only replay with no network, highlighted in the actual workbench](docs/images/annotated-walkthrough-poster.jpg)](https://github.com/MahdiNavaei/Karnamag/releases/download/v0.1.0-preview/Karnamag-v0.1.0-interactive-walkthrough.mp4)

[Watch/download the main walkthrough](https://github.com/MahdiNavaei/Karnamag/releases/download/v0.1.0-preview/Karnamag-v0.1.0-interactive-walkthrough.mp4) · [48-second guided edit](https://github.com/MahdiNavaei/Karnamag/releases/download/v0.1.0-preview/Karnamag-v0.1.0-guided-demo.mp4) · [Original unannotated recording](https://github.com/MahdiNavaei/Karnamag/releases/download/v0.1.0-preview/Karnamag-v0.1.0-real-walkthrough.mp4) · [Release and provenance](https://github.com/MahdiNavaei/Karnamag/releases/tag/v0.1.0-preview)

Recorded directly from the installed preview wheel in Chromium using synthetic fixtures. Brief pauses, English callouts and arrows highlight the actual UI controls and evidence, then the original workflow resumes. Includes trace inspection, recorded-only replay with no network, deterministic comparison and observed-trace policy evaluation. Original instrumental background music; no live model inference.

## Quickstart

**Case study evidence:** [Reproduce a lost acknowledgement and duplicate ticket](docs/case-studies/lost-ack/README.md) using an actual local SQLite mutation, fault injection, recorded-only replay and a destination-side idempotency fix. Controlled experiment; no live LLM or external service.

[Try a reproducible agent regression test](docs/11-reproduce-agent-regression.md): compare synthetic traces, observe a mismatch, and turn an observed policy check into a CI gate. Commands independently verified against the released wheel.

Requires Python 3.11+. The runtime has no third-party dependencies. The optional browser-test dependency is pinned in `pyproject.toml`.

```bash
python -m pip install .
arl demo --output /tmp/arl-demo.json
arl validate /tmp/arl-demo.json
printf '[{"boundary":"model","operation":"chat.completions","request":{"messages":[{"role":"user","content":"Find a synthetic order"}]}},{"boundary":"tool","operation":"lookup_order","request":{"order_id":"DEMO-104"}}]' > /tmp/arl-requests.json
arl replay /tmp/arl-demo.json --requests /tmp/arl-requests.json
arl diff /tmp/arl-demo.json /tmp/arl-demo.json
arl import /tmp/arl-demo.json --store /tmp/arl-cases
arl workbench --store /tmp/arl-cases --port 8765
```

Open `http://127.0.0.1:8765`. The workbench stores validated JSON cases on the local machine. Create the clearly labeled synthetic example, inspect a selected step, compare the synthetic baseline and candidate, run recorded-only replay, evaluate the observed trace against the bundled starter policy, and export the policy report. Import accepts one `arl-case/0.1` JSON case. No button runs an agent, provider, or live tool.

Capture observes only the explicitly invoked loopback HTTP or caller-selected registered-tool boundary; it does not prove full run completeness or real model inference. The benchmark is synthetic. Replay returns recorded response values in order. It does not import recorded code, invoke tools, call providers, or make network requests. A mismatch or missing/extra request exits with an error. If a request contains masked credential fields, replay compares normalized placeholders and reports that original credential values were not compared.

## Fixture workflow

`arl capture input.json case.json` reads a bounded JSON array of records with exactly `boundary`, `operation`, `request`, and `response`. Provenance must be declared as `recorded_mock` or `synthetic`; this adapter does not observe an SDK or prove that a response was actually captured.

`arl import case.json --store ./cases` validates the case and writes it under its UUID filename. The importer takes no archive, module, or destination path from case content. It refuses a symlink store and never overwrites a case.

## Local HTTP and registered-tool capture

The opt-in `arl capture-openai-http` command sends one synchronous `/v1/chat/completions` request to a literal loopback IP address and records the observed JSON response:

```bash
arl capture-openai-http \
  --endpoint http://127.0.0.1:8000/v1/chat/completions \
  --request /tmp/chat-request.json \
  --output /tmp/local-http-case.json
```

This boundary uses a direct HTTP/1.1 connection, does not consult ambient proxy settings, rejects non-loopback hosts, follows no redirects, and accepts no query string or URL credentials. An optional local server key comes from `ARL_API_KEY` (or the explicitly named `--api-key-env` variable); it is sent only to the loopback server and is not stored in the case or printed. Before each HTTP or tool side effect, capture reserves event count and conservative aggregate case capacity. Captured request and response values are redacted before they are retained in session state. If a returned response exceeds the limit or cannot be represented within the reserved aggregate bound, the result is marked with a stable capture_error, the session becomes blocked, and subsequent side effects are rejected. The maximum event count is 1,000. HTTP status/error bodies are captured as observed data; transport failures retain only a stable error category.

The case provenance stays `recorded_mock` for schema compatibility. Its source is `local-capture-deterministic-mock` by default or `local-capture-caller-declared-inference` when explicitly selected with `--observation caller_declared_local_inference`. The latter is only the caller's label; it is not attestation, and this repository has not verified real inference or provider identity. The adapter supports synchronous, non-streaming chat completions only. Streaming and async are reported as unsupported. The response's tool calls are recorded, never automatically executed.

Python callers can use `CaptureSession.invoke_tool(name, arguments, registry)` to explicitly invoke one registered synchronous handler and append the result to the same ordered trace. The caller supplies the registry and chooses when to invoke it. Unknown tools, exceptions, and async results are represented as bounded error data without recording exception messages. This is not an MCP protocol client. Replaying the resulting case never calls a handler or network.

## Workbench boundary

The workbench binds to IPv4 loopback, checks the exact Host on every request, requires a per-process HttpOnly session cookie for all `/api/*` reads, and checks any supplied Origin plus Fetch Metadata against same-origin. State-changing calls also require the CSRF header. It serves package-local assets with a restrictive content security policy. Case IDs are UUIDs, case files are read only from the configured store, imports are bounded and validated before writing, and untrusted trace text is rendered as text. Request logging is disabled to avoid writing case data to console output. The local store contains user-imported data; choose an appropriate directory and retention policy.

This is a local developer tool, not a hardened multi-user service. Host, Origin, session, SameSite, and CSRF checks are browser request guards; they do not isolate users or protect against another process running as the same OS user. The browser UI and API expose observed evidence only: the case format does not establish capture completeness or prove an absence of unobserved actions.

## Deterministic policy gate

The `arl-policy/0.1` subset checks a tool allow-list, a small declared argument type contract, and an observed tool-call count budget:

```bash
arl capture examples/policy-pass-input.json /tmp/pass.json --provenance synthetic
arl policy /tmp/pass.json --policy examples/policy.json --format json --output /tmp/pass-report.json
arl policy /tmp/pass.json --policy examples/policy.json --format junit
arl policy /tmp/pass.json --policy examples/policy.json --format markdown
```

Exit codes are stable: `0` PASS, `1` FAIL, `2` malformed/unsupported input, and `3` INSUFFICIENT_EVIDENCE. `require_approval` returns insufficient evidence when tool calls exist because approval events and ordering are not represented. Configured retry, token, and cost limits also return insufficient evidence because this schema does not record those measurements. Missing evidence never passes. CI runs a passing and a failing synthetic fixture and checks the expected verdicts.

## Synthetic contract benchmark

Run the checked-in versioned synthetic dataset:

```bash
arl benchmark --dataset examples/benchmark-0.1.json
```

The report records measured per-scenario elapsed time and pass/fail assertions for exact equality and first-divergence behavior. Its scope is only synthetic trace-diff contract conformance. A PASS is not external accuracy, model quality, provider performance, or real-agent reliability. This benchmark makes zero network and live-model calls.

## Data and security boundaries

Cases use the strict [arl-case/0.1 schema](schema/arl-case-0.1.schema.json), canonical SHA-256 integrity checks, a 1 MiB total file/input limit, 1,000 event limit, 128,000 byte per-payload limit, and 20-level JSON depth ceiling. JSON duplicate keys, unsupported fields/events, malformed relationships, altered payloads, unredacted known credentials, and mismatched integrity values are rejected. Writes use a same-directory temporary file and atomic link/replace behavior; default output refuses overwrite.

SHA-256 values here detect accidental or unsophisticated alteration. They are self-authored and unsigned, so they do **not** establish authenticity or prove who recorded a case. Common credential field names and bearer tokens are redacted. The filter cannot find every secret or personal datum. Redaction paths are JSON Pointers with escaped segments and contain field locations, not secret values.

## ReproAgent compatibility

Karnamag uses its own `arl-case/0.1` envelope and does not import or depend on ReproAgent. ReproAgent publishes a distinct `agentcase` 0.1 model. A separately tested explicit mapper is required before claiming interoperability.

## Development

```bash
python -m unittest discover -s tests -v
python -m pip install '.[workbench-test,package-test]'
python -m playwright install chromium
python tests/e2e_workbench.py artifacts
```

CI runs the full unit/API suite, CLI and policy fixtures, and a real Chromium workbench journey. It checks create/import/inspect/replay/compare/policy export, inert rendering of hostile-looking text, keyboard focus, and horizontal overflow at 1440, 1024, and 390 pixels. Screenshots, the JSON policy report, sdist, wheel, and `SHA256SUMS` are uploaded as the `arl-package-and-browser-evidence` Actions artifact for 14 days. For the verified local-preview software checkpoint (`45c531c`), see [push CI #47](https://github.com/MahdiNavaei/Karnamag/actions/runs/52559729784), [PR CI #48](https://github.com/MahdiNavaei/Karnamag/actions/runs/52559738477) and [package/browser evidence](https://github.com/MahdiNavaei/Karnamag/actions/runs/52559729784/artifacts/18161825317). See [architecture](docs/03-architecture.md), [trace/replay contract](docs/04-trace-replay-contract.md), [security model](docs/05-security-privacy.md), [UI/UX plan](docs/06-ui-ux.md), and [release gates](docs/08-roadmap-release.md).

## Current release gates

Gate status is limited to evidence in this repository and the current branch. The CI run linked below is authoritative for the head it checks.

| Gate | Status | Evidence and limits |
|---|---|---|
| G0 scope and licensing | PARTIAL | Shipped web assets are local first-party files with no CDN/font imports; runtime dependencies are empty and direct build/test dependencies are pinned. No complete dependency license/SBOM attestation. |
| G1 schema and normalization | PASS | Strict arl-case/0.1 envelope, canonical hashes, bounded JSON, malformed/unknown/tamper/redaction-path checks. Broader agent event taxonomies are outside this release scope. |
| G2 sensitive data | PASS | Known credential/bearer redaction, immediate stored-state redaction, bounded payload/aggregate/event metadata, and defensive result copies. General PII detection is unsupported. |
| G3 recorded replay | PASS | Exact ordered recorded-response replay, divergence/exhaustion checks, and network/tool tripwire. No agent-entrypoint or live replay. |
| G4 runtime isolation | NOT_TESTED | No sandbox is claimed or included. |
| G5 policy and CI | PASS | Supported allow-list, declared type, and call-count contracts have real pass/fail CI fixtures; unavailable approval/retry/token/cost evidence returns INSUFFICIENT_EVIDENCE and is not supported as a passing claim. |
| G6 benchmark | PARTIAL | Versioned synthetic diff-contract assertions only; no external accuracy or model quality. |
| G7 UI and accessibility | PARTIAL | Real Chromium journey, keyboard focus, and responsive checks pass; independent assistive-technology review pending. |
| G8 packaging and install | PASS | sdist/wheel, clean isolated wheel install, CLI/assets smoke checks, pip check, and SHA-256 manifest pass in CI. No package index publication; the historical distribution name is retained for compatibility. |
| G9 security and operations | PASS | Local same-origin/session/API guards and capture boundary adversarial tests pass. No production multi-user isolation, malicious same-user process protection, sandbox, or complete PII protection. |
| G10 release evidence | PARTIAL | CI evidence and checksummed artifacts; packages are unsigned. Public preview availability is listed under GitHub Releases. |

## License

Apache-2.0. See [LICENSE](LICENSE).
