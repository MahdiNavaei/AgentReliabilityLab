# System architecture

**Design proposal, not shipped.**

```mermaid
flowchart LR
  A[Authorized agent runtime] --> B[Capture adapters]
  B --> C[Trust boundary: redact and normalize]
  C --> D[Versioned AgentCase bundle and local store]
  D --> E[Schema, hashes, coverage validation]
  E --> F[Offline replay engine]
  E --> G[Trace inspector and diff]
  E --> H[Policy and contract evaluators]
  F --> I[Fixture generator]
  H --> I
  I --> J[CI release gate]
  G --> K[Offline evidence workbench]
  J --> K
  E --> L[Opt-in sandbox runner]
  L --> K
```

## Component boundaries
| Component | Responsibility | Provisional interface |
|---|---|---|
| Capture SDK | Explicit sync/async adapter boundaries; stream assembly; preserve agent call semantics; never log auth headers. | capture scope and event sink, failure/cancellation state |
| Adapter kit | OpenAI-compatible SDK, Ollama, LangGraph, MCP, OTLP import. Versioned capabilities and conformance fixtures for each. | normalized event, capabilities manifest |
| Validator | Strict schema, graph/sequence integrity, bounded payloads, artifact digest and redaction metadata. | validate(bundle) -> verdict + findings |
| Storage | Immutable case JSON and content-addressed artifacts. SQLite metadata index only; transaction and crash recovery. | put/get/list/export, no arbitrary path writes |
| Replay | Match normalized ordered interactions; return recorded data; reject mismatch. No dynamic code from trace. | replay(case, explicitly registered entrypoint, mode) |
| Diff | Align by stable causal identity and request fingerprint; distinguish inserted, removed, changed and ambiguous steps. | diff(baseline, candidate) -> typed differences |
| Policy engine | Declarative tool schema, authorization, approval, budget and temporal invariants. | evaluate(trace, versioned policy) |
| Evaluators | Deterministic outcomes, optional local judge, paired benchmark and thresholds. | test manifest, evidence, scores and confidence |
| Workbench | Local Next.js or Vite/React UI with FastAPI read-only data API if needed; offline report bundle for sharing. | scoped case/step, comparison and report queries |
| CI release gate | Reproducible CLI exit codes, JSON/JUnit and Markdown artifacts; protect critical regressions. | verify manifest and emit signed/checksummed report |

## Proposed technology choices
- Python 3.11+ core with Pydantic for contracts, pytest, CLI via Typer or argparse. Prefer adapter composition over global monkey-patching.
- TypeScript/React frontend with design tokens, accessible SVG/virtualized timeline; evaluate standalone offline static report bundle separately.
- SQLite plus content-addressed files on a single local instance; Postgres/object store and team RBAC only after explicit team deployment scope.
- OpenTelemetry GenAI convention mapping: lossless where representable, explicit unknown otherwise. No mapping that turns trace order into invented causal links.
- Docker Compose for optional local workbench; vanilla CLI and static report remain Docker-free. No paid service required.

## Architectural decisions (proposed)
ADR-001: portable data format is canonical; a database is an index, not the sole evidence authority.
ADR-002: recorded artifacts are untrusted data; executable entrypoints come from explicit local configuration.
ADR-003: pure offline replay and live sandbox evaluation have separate API types, visual badges and evidence.
ADR-004: deterministic policy verdicts never depend on an LLM judge. Probabilistic metrics support, not override, release gates.
ADR-005: integration through ReproAgent public interfaces where compatible; keep separate release/version histories.
ADR-006: strict fail-closed defaults and no automatic execution of previously recorded external operations.
ADR-007: local-only UI by default, telemetry opt-in, no automatic trace sharing.
ADR-008: scope product vertically (capture -> inspect -> replay -> regression) before broad infrastructure.

## Deployment and failure semantics
Local CLI writes to a user-approved data directory; local UI binds loopback and uses per-session authorization for writes. Import validates in a temp area; only validated data moves into the case store. Failed records/quarantines retain sanitized reason codes. Background evaluation jobs have atomic claim, bounded workers, cancellation, timeout, idempotency and snapshots of configuration. Never claim replay succeeded merely because a trace opened. Office/team mode requires separately verified multi-tenant isolation, audit, backup and incident-response acceptance.
