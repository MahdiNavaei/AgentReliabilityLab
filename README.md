# AgentReliabilityLab

**Local-first foundations for validating and replaying recorded AI agent interactions without repeating real-world side effects.**

> **Status: early foundation, not a public release.** This branch implements a small Python package and CLI for one explicitly labeled JSON fixture adapter. It does not yet include a live SDK adapter, policy engine, benchmark, visual workbench, or sandbox runner.

## Quickstart

Requires Python 3.11+. The runtime has no third-party dependencies. Build tooling is pinned in `pyproject.toml`.

```bash
python -m pip install .
arl demo --output /tmp/arl-demo.json
arl validate /tmp/arl-demo.json
printf '[{"boundary":"model","operation":"chat.completions","request":{"messages":[{"role":"user","content":"Find a synthetic order"}]}},{"boundary":"tool","operation":"lookup_order","request":{"order_id":"DEMO-104"}}]' > /tmp/arl-requests.json
arl replay /tmp/arl-demo.json --requests /tmp/arl-requests.json
arl diff /tmp/arl-demo.json /tmp/arl-demo.json
```

The example is synthetic. `replay` returns the captured response values in order. It does not import recorded code, invoke tools, call providers, or make network requests. A mismatch or missing/extra request exits with an error.

## Fixture workflow

`arl capture input.json case.json` normalizes a JSON array of records with `boundary`, `operation`, `request`, and `response`. The default provenance is `recorded_mock`; pass `--provenance synthetic` for fabricated data. This adapter does not observe an agent SDK or prove that a response was actually captured.

`arl import case.json --store ./cases` validates the case and writes it under its UUID filename. The importer takes no archive, module, or destination path from case content. Existing files are never overwritten.

Every case is bounded to 1 MiB and 1,000 events. The canonical JSON schema is [arl-case/0.1](schema/arl-case-0.1.schema.json); the Python validator also checks event order, payload digests, and whole-case integrity. Redaction masks common credential fields and bearer tokens before persistence. Redaction is a conservative filter and does not guarantee removal of all sensitive content.

## Development

```bash
python -m unittest discover -s tests -v
```

See [the product and architecture docs](docs/03-architecture.md), [trace/replay contract](docs/04-trace-replay-contract.md), [security model](docs/05-security-privacy.md), [UI/UX plan](docs/06-ui-ux.md), and [release gates](docs/08-roadmap-release.md). These remain broader design targets.

## ReproAgent compatibility

AgentReliabilityLab uses its own `arl-case/0.1` envelope and does not import or depend on ReproAgent. ReproAgent publishes a distinct `agentcase` 0.1 model with UUID event IDs and event types such as `model.request` and `tool.call`. A separately tested explicit mapper is required before claiming interoperability.

## Current release gates

- **G0 scope/licensing:** partial; repository license is Apache-2.0 and this slice uses original code.
- **G1 schema/normalization:** partial; versioned, bounded JSON envelope and canonical hashes exist; broader event taxonomy is deferred.
- **G2 sensitive data:** partial; common secret patterns are redacted; no complete PII detector or export review exists.
- **G3 recorded replay:** partial; strict data-only response projection and mismatch/exhaustion errors exist for fixture cases; no application entrypoint execution.
- **G4 runtime isolation:** not tested; replay does not execute an application or make network calls.
- **G5 policy/CI:** not tested beyond package tests and CLI smoke workflow; no policy gate.
- **G6 benchmark:** not tested.
- **G7 UI accessibility/E2E:** not tested; no UI.
- **G8 packaging/install:** partial; local package install is in CI, but no clean external install or published distribution.
- **G9 security/operations:** partial; focused unit cases only, no independent security review.
- **G10 release evidence:** not passed; this branch is not a release.

## License

Apache-2.0. See [LICENSE](LICENSE).
