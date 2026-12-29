# Trace, evidence and replay contract

Design draft v0.1. Start from the ReproAgent AgentCase public schema; create an explicitly mapped extension rather than break existing readers. Example below illustrates planned Lab envelope, not a released wire format.

```json
{
  "schema_version": "lab-case/0.1-draft",
  "case_id": "case-demo-001",
  "execution_id": "exec-demo-001",
  "mode": "observed",
  "capture": {"complete": false, "gaps": ["tool:external_lookup"], "redaction_policy": "local-v1"},
  "environment": {"agent_version": "example", "model": "configured-local-model", "seed": null},
  "events": [
    {"id": "e1", "seq": 0, "kind": "model_request", "parent_id": null, "payload_ref": "sha256:<digest>"},
    {"id": "e2", "seq": 1, "kind": "model_response", "parent_id": "e1", "payload_ref": "sha256:<digest>"}
  ],
  "artifact_manifest": [{"digest": "sha256:<digest>", "media_type": "application/json", "redacted": true}]
}
```

## Requirements
- Versioned strict schema; unique IDs, monotonic sequence, validated parent links and causal relationships, no orphan terminals. Async events need correlation IDs plus explicitly known partial order.
- Event kinds: model request/response, tool request/result/error, retrieval, approval request/decision, memory read/write, state snapshot, retry, timeout/cancel and run termination. Capture names and status; don't infer private reasoning.
- Store timestamps, durations, tokens/cost only when measured with units and source; distinguish unknown and estimated. Capture model ID/provider version, prompt/config hashes and adapter version without raw secrets.
- Payload content-addressing SHA-256, canonical serialization, separate digest of redacted payload versus original when feasible without storing raw. Manifest covers artifacts, schema version and generation provenance. Hash is integrity evidence, not identity/authenticity.
- Bounded import sizes and archive entries; strict schema versions; reject unsupported or mixed versions rather than silently truncate.

## Replay modes and what they guarantee
| Mode | Allowed | Verdict boundary |
|---|---|---|
| Inspect | Data parsing only | VALID/INVALID; no execution claims |
| Recorded-response replay | Local explicitly supplied entrypoint; only recorded results at instrumented model/tool boundaries | Exact covered interaction match, no silent fallback. Uncaptured external effects make claim incomplete. |
| Sandbox replay | Isolated disposable execution, deny external egress by default, stubs/read-only test data | Verify actual environment controls and side-effect expectations; reject escape/mismatch. |
| Live candidate evaluation | Explicit operator approval and allowed test provider/tools only | Nondeterministic result with costs, time and safety boundaries; never called deterministic. |
| Counterfactual fork | Verified recorded prefix, one explicit variation, isolated tail | Preserve parent lineage and changed step; no live tail unless explicitly selected/authorized. |

Fail on missing, mismatched, out-of-order or extra unconsumed interactions. Do not retry live to make a failure look successful. Split verdict status: PASSED, FAILED, INSUFFICIENT_EVIDENCE, BLOCKED, SKIPPED. Reports must say which mode and which signals are not captured.

## API/CLI proposal
- `arl inspect CASE`, `arl validate CASE`, `arl replay CASE --mode recorded --entrypoint ...`
- `arl diff BASELINE CANDIDATE`, `arl policy CASE --spec policy.yaml`
- `arl verify --manifest benchmark.yaml --output report.json`, `arl export CASE --redacted --format viewer`
Names are proposed only; no CLI currently installed.
