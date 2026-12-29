# AgentReliabilityLab

**Local-first foundations for validating and replaying recorded AI agent interactions without repeating real-world side effects.**

> **Status: early foundation, not a public release.** This branch includes a local browser workbench, an opt-in loopback OpenAI-compatible HTTP capture boundary, explicit registered-tool capture, and a synthetic contract benchmark. It does not perform real model inference, connect to remote providers, run an agent, or provide a sandbox.

## Quickstart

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

The fixture is synthetic. Replay returns recorded response values in order. It does not import recorded code, invoke tools, call providers, or make network requests. A mismatch or missing/extra request exits with an error. If a request contains masked credential fields, replay compares normalized placeholders and reports that original credential values were not compared.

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

This boundary uses a direct HTTP/1.1 connection, does not consult ambient proxy settings, rejects non-loopback hosts, follows no redirects, and accepts no query string or URL credentials. An optional local server key comes from `ARL_API_KEY` (or the explicitly named `--api-key-env` variable); it is sent only to the loopback server and is not stored in the case or printed. Request and response JSON are bounded and redacted by the existing case normalizer. HTTP status/error bodies are captured as observed data; transport failures retain only a stable error category.

The case provenance is `recorded_mock` with source `local-openai-http`. It means a request/response was observed at the HTTP boundary; it does not prove real inference or provider identity. The adapter supports synchronous, non-streaming chat completions only. Streaming and async are reported as unsupported. The response's tool calls are recorded, never automatically executed.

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

AgentReliabilityLab uses its own `arl-case/0.1` envelope and does not import or depend on ReproAgent. ReproAgent publishes a distinct `agentcase` 0.1 model. A separately tested explicit mapper is required before claiming interoperability.

## Development

```bash
python -m unittest discover -s tests -v
python -m pip install '.[workbench-test]'
python -m playwright install chromium
python tests/e2e_workbench.py artifacts
```

CI runs the full unit/API suite, CLI and policy fixtures, and a real Chromium workbench journey. It checks create/import/inspect/replay/compare/policy export, inert rendering of hostile-looking text, keyboard focus, and horizontal overflow at 1440, 1024, and 390 pixels. Screenshots and a JSON policy report are uploaded as the `workbench-browser-evidence` Actions artifact for 14 days. See [architecture](docs/03-architecture.md), [trace/replay contract](docs/04-trace-replay-contract.md), [security model](docs/05-security-privacy.md), [UI/UX plan](docs/06-ui-ux.md), and [release gates](docs/08-roadmap-release.md).

## Current release gates

- **G0 scope/licensing:** partial; Apache-2.0 and original implementation.
- **G1 schema/normalization:** partial; strict bounded fixture format and canonical integrity checks, not the planned broad event taxonomy.
- **G2 sensitive data:** partial; known credential redaction and import revalidation; no complete PII detector or export review.
- **G3 recorded replay:** partial; exact event order with explicit credential-normalization limitations; no app-entrypoint execution.
- **G4 runtime isolation:** not tested; no sandbox runner.
- **G5 policy/CI:** partial; allow-list/schema/tool-count gate plus synthetic CI pass/fail fixtures; approval and retry/token/cost evidence unavailable.
- **G6 benchmark:** partial; versioned synthetic diff-contract scenarios and measured assertion outcomes; no external accuracy or model-quality claim.
- **G7 UI accessibility/E2E:** automated Chromium journey, keyboard focus, and responsive checks pass in CI; independent assistive-technology review remains pending.
- **G8 packaging/install:** partial; local package installation in CI, no published distribution or independent clean install.
- **G9 security/operations:** partial; focused adversarial and API boundary tests, no independent review.
- **G10 release evidence:** not passed; branch remains a draft, not a release.

## License

Apache-2.0. See [LICENSE](LICENSE).
