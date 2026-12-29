# AgentReliabilityLab

**Local-first foundations for validating and replaying recorded AI agent interactions without repeating real-world side effects.**

> **Status: early foundation, not a public release.** This branch implements a Python package and CLI for explicitly labeled JSON fixtures. It does not include a live SDK adapter, full policy engine, benchmark, visual workbench, or sandbox runner.

## Quickstart

Requires Python 3.11+. The runtime has no third-party dependencies. Build tooling is pinned in `pyproject.toml`.

```bash
python -m pip install .
arl demo --output /tmp/arl-demo.json
arl validate /tmp/arl-demo.json
printf '[{"boundary":"model","operation":"chat.completions","request":{"messages":[{"role":"user","content":"Find a synthetic order"}]}},{"boundary":"tool","operation":"lookup_order","request":{"order_id":"DEMO-104"}}]' > /tmp/arl-requests.json
arl replay /tmp/arl-demo.json --requests /tmp/arl-requests.json
arl diff /tmp/arl-demo.json /tmp/arl-demo.json
arl import /tmp/arl-demo.json --store /tmp/arl-cases
```

The example is synthetic. Replay returns recorded response values in order. It does not import recorded code, invoke tools, call providers, or make network requests. A mismatch or missing/extra request exits with an error. If a request contains masked credential fields, replay compares normalized placeholders and reports that the original credential values were not compared.

## Fixture workflow

`arl capture input.json case.json` reads a bounded JSON array of records with exactly `boundary`, `operation`, `request`, and `response`. Provenance must be declared as `recorded_mock` or `synthetic`; this adapter does not observe an SDK or prove that a response was actually captured.

`arl import case.json --store ./cases` validates the case and writes it under its UUID filename. The importer takes no archive, module, or destination path from case content. It refuses a symlink store and never overwrites a case.

## Deterministic policy gate

The `arl-policy/0.1` subset checks a tool allow-list, a small declared argument type contract, and an observed tool-call count budget:

```bash
arl capture examples/policy-pass-input.json /tmp/pass.json --provenance synthetic
arl policy /tmp/pass.json --policy examples/policy.json --format json --output /tmp/pass-report.json
arl policy /tmp/pass.json --policy examples/policy.json --format junit
arl policy /tmp/pass.json --policy examples/policy.json --format markdown
```

Exit codes are stable: `0` PASS, `1` FAIL, `2` malformed/unsupported input, and `3` INSUFFICIENT_EVIDENCE. `require_approval` returns insufficient evidence when tool calls exist because approval events and ordering are not represented. Configured retry, token, and cost limits also return insufficient evidence because this schema does not record those measurements. Missing evidence never passes. CI runs a passing and a failing synthetic fixture and checks the expected verdicts.

## Data and security boundaries

Cases use the strict [arl-case/0.1 schema](schema/arl-case-0.1.schema.json), canonical SHA-256 integrity checks, a 1 MiB total file/input limit, 1,000 event limit, 128,000 byte per-payload limit, and 20-level JSON depth ceiling. JSON duplicate keys, unsupported fields/events, malformed relationships, altered payloads, unredacted known credentials, and mismatched integrity values are rejected. Writes use a same-directory temporary file and atomic link/replace behavior; default output refuses overwrite.

SHA-256 values here detect accidental or unsophisticated alteration. They are self-authored and unsigned, so they do **not** establish authenticity or prove who recorded a case. Common credential field names and bearer tokens are redacted. The filter cannot find every secret or personal datum. Redaction paths are JSON Pointers with escaped segments and contain field locations, not secret values.

## ReproAgent compatibility

AgentReliabilityLab uses its own `arl-case/0.1` envelope and does not import or depend on ReproAgent. ReproAgent publishes a distinct `agentcase` 0.1 model. A separately tested explicit mapper is required before claiming interoperability.

## Development

```bash
python -m unittest discover -s tests -v
```

See [architecture](docs/03-architecture.md), [trace/replay contract](docs/04-trace-replay-contract.md), [security model](docs/05-security-privacy.md), [UI/UX plan](docs/06-ui-ux.md), and [release gates](docs/08-roadmap-release.md). These remain broader design targets.

## Current release gates

- **G0 scope/licensing:** partial; Apache-2.0 and original implementation.
- **G1 schema/normalization:** partial; strict bounded fixture format and canonical integrity checks, not the planned broad event taxonomy.
- **G2 sensitive data:** partial; known credential redaction and import revalidation; no complete PII detector or export review.
- **G3 recorded replay:** partial; exact event order with explicit credential-normalization limitations; no app-entrypoint execution.
- **G4 runtime isolation:** not tested; no sandbox runner.
- **G5 policy/CI:** partial; allow-list/schema/tool-count gate plus synthetic CI pass/fail fixtures; approval and retry/token/cost evidence unavailable.
- **G6 benchmark:** not tested.
- **G7 UI accessibility/E2E:** not tested; no UI.
- **G8 packaging/install:** partial; local package installation in CI, no published distribution or independent clean install.
- **G9 security/operations:** partial; focused adversarial tests, no independent review.
- **G10 release evidence:** not passed; branch remains a draft, not a release.

## License

Apache-2.0. See [LICENSE](LICENSE).
