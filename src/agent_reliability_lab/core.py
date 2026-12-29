"""Versioned JSON cases, conservative redaction, offline replay and deterministic diff."""
from __future__ import annotations

import hashlib
import json
import re
import uuid
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "arl-case/0.1"
MAX_CASE_BYTES = 1_048_576
MAX_EVENTS = 1_000
MAX_DEPTH = 20
SECRET_KEYS = re.compile(r"(authorization|api[_-]?key|token|password|secret|credential)", re.I)
BEARER = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]+")


class CaseError(ValueError):
    """Invalid, unsupported, or unsafe case input."""


class ReplayError(CaseError):
    """Recorded replay could not satisfy the requested interaction stream."""


def canonical(value: Any) -> bytes:
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                          allow_nan=False).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise CaseError(f"value is not canonical JSON: {exc}") from exc


def _pairs_no_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise CaseError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _depth(value: Any, level: int = 0) -> None:
    if level > MAX_DEPTH:
        raise CaseError("JSON nesting exceeds the maximum depth")
    if isinstance(value, dict):
        for key, child in value.items():
            if not isinstance(key, str):
                raise CaseError("object keys must be strings")
            _depth(child, level + 1)
    elif isinstance(value, list):
        for child in value:
            _depth(child, level + 1)
    elif isinstance(value, float) and not __import__("math").isfinite(value):
        raise CaseError("non-finite numbers are not supported")
    elif not (value is None or isinstance(value, (str, int, float, bool))):
        raise CaseError("non-JSON value is not supported")


def loads_case(data: str | bytes) -> dict[str, Any]:
    raw = data.encode("utf-8") if isinstance(data, str) else data
    if len(raw) > MAX_CASE_BYTES:
        raise CaseError(f"case exceeds {MAX_CASE_BYTES} bytes")
    try:
        obj = json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs_no_duplicates,
                         parse_constant=lambda value: (_ for _ in ()).throw(CaseError(f"invalid number: {value}")))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise CaseError(f"invalid UTF-8 JSON: {exc}") from exc
    if not isinstance(obj, dict):
        raise CaseError("case root must be an object")
    validate_case(obj)
    return obj


def _redact(value: Any, path: str = "") -> tuple[Any, list[str]]:
    records: list[str] = []
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for key, child in value.items():
            child_path = f"{path}/{key}"
            if SECRET_KEYS.search(key):
                out[key] = "[REDACTED]"
                records.append(child_path)
            else:
                out[key], nested = _redact(child, child_path)
                records.extend(nested)
        return out, records
    if isinstance(value, list):
        out_list = []
        for index, child in enumerate(value):
            item, nested = _redact(child, f"{path}/{index}")
            out_list.append(item)
            records.extend(nested)
        return out_list, records
    if isinstance(value, str):
        redacted = BEARER.sub("Bearer [REDACTED]", value)
        if redacted != value:
            records.append(path or "/")
        return redacted, records
    return value, records


def fingerprint(value: Any) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


def make_case(interactions: list[dict[str, Any]], *, source: str = "mock-fixture",
              provenance: str = "synthetic") -> dict[str, Any]:
    if len(interactions) > MAX_EVENTS:
        raise CaseError(f"case exceeds {MAX_EVENTS} events")
    events: list[dict[str, Any]] = []
    redactions: list[str] = []
    for seq, item in enumerate(interactions):
        if not isinstance(item, dict):
            raise CaseError(f"interaction {seq} must be an object")
        boundary, operation = item.get("boundary"), item.get("operation")
        if boundary not in ("model", "tool") or not isinstance(operation, str) or not operation:
            raise CaseError(f"interaction {seq} needs boundary=model|tool and operation")
        if "request" not in item or "response" not in item:
            raise CaseError(f"interaction {seq} needs request and recorded response")
        request, req_redactions = _redact(item["request"], f"/events/{seq}/request")
        response, res_redactions = _redact(item["response"], f"/events/{seq}/response")
        redactions.extend(req_redactions + res_redactions)
        event = {
            "event_id": str(uuid.uuid4()), "seq": seq, "kind": "interaction",
            "boundary": boundary, "operation": operation, "request": request,
            "request_sha256": fingerprint(request), "response": response,
            "response_sha256": fingerprint(response),
        }
        events.append(event)
    body = {
        "schema_version": SCHEMA_VERSION,
        "case_id": str(uuid.uuid4()),
        "mode": "recorded_fixture",
        "provenance": {"kind": provenance, "source": source},
        "redaction": {"policy": "arl-safe-v1", "paths": redactions},
        "events": events,
    }
    body["integrity"] = {"algorithm": "sha256", "digest": fingerprint(body)}
    validate_case(body)
    return body


def validate_case(case: dict[str, Any]) -> None:
    if set(case) != {"schema_version", "case_id", "mode", "provenance", "redaction", "events", "integrity"}:
        raise CaseError("case fields do not match arl-case/0.1")
    if case["schema_version"] != SCHEMA_VERSION:
        raise CaseError(f"unsupported schema_version: {case['schema_version']!r}")
    try:
        uuid.UUID(case["case_id"])
    except (ValueError, TypeError, AttributeError) as exc:
        raise CaseError("case_id must be a UUID") from exc
    if case["mode"] != "recorded_fixture":
        raise CaseError("only recorded_fixture cases are supported in this release")
    provenance = case["provenance"]
    if not isinstance(provenance, dict) or set(provenance) != {"kind", "source"}:
        raise CaseError("provenance must declare kind and source")
    if provenance["kind"] not in ("synthetic", "recorded_mock") or not isinstance(provenance["source"], str) or not provenance["source"]:
        raise CaseError("provenance must explicitly label synthetic or recorded_mock source")
    redaction = case["redaction"]
    if not isinstance(redaction, dict) or set(redaction) != {"policy", "paths"} or redaction["policy"] != "arl-safe-v1" or not isinstance(redaction["paths"], list):
        raise CaseError("invalid redaction metadata")
    events = case["events"]
    if not isinstance(events, list) or len(events) > MAX_EVENTS:
        raise CaseError("events must be a bounded array")
    ids: set[str] = set()
    for seq, event in enumerate(events):
        expected = {"event_id", "seq", "kind", "boundary", "operation", "request", "request_sha256", "response", "response_sha256"}
        if not isinstance(event, dict) or set(event) != expected:
            raise CaseError(f"event {seq} has unsupported or missing fields")
        try:
            uuid.UUID(event["event_id"])
        except (ValueError, TypeError, AttributeError) as exc:
            raise CaseError(f"event {seq} event_id must be a UUID") from exc
        if event["event_id"] in ids:
            raise CaseError(f"duplicate event_id at sequence {seq}")
        ids.add(event["event_id"])
        if type(event["seq"]) is not int or event["seq"] != seq:
            raise CaseError(f"event ordering mismatch at sequence {seq}")
        if event["kind"] != "interaction":
            raise CaseError(f"unsupported event kind at sequence {seq}: {event['kind']!r}")
        if event["boundary"] not in ("model", "tool") or not isinstance(event["operation"], str) or not event["operation"]:
            raise CaseError(f"unsupported interaction boundary or operation at sequence {seq}")
        for field in ("request", "response"):
            _depth(event[field])
            if isinstance(event[field], (dict, list)) and len(canonical(event[field])) > 128_000:
                raise CaseError(f"event {seq} {field} exceeds 128000 bytes")
            if fingerprint(event[field]) != event[field + "_sha256"]:
                raise CaseError(f"event {seq} {field} digest mismatch")
    integrity = case["integrity"]
    if not isinstance(integrity, dict) or set(integrity) != {"algorithm", "digest"} or integrity["algorithm"] != "sha256":
        raise CaseError("invalid integrity metadata")
    body = {key: value for key, value in case.items() if key != "integrity"}
    if integrity["digest"] != fingerprint(body):
        raise CaseError("case integrity digest mismatch")


def read_case(path: str | Path) -> dict[str, Any]:
    file_path = Path(path)
    try:
        with file_path.open("rb") as handle:
            data = handle.read(MAX_CASE_BYTES + 1)
    except OSError as exc:
        raise CaseError(f"cannot read {file_path}: {exc}") from exc
    return loads_case(data)


def write_case(path: str | Path, case: dict[str, Any], *, overwrite: bool = False) -> None:
    validate_case(case)
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    mode = "wb" if overwrite else "xb"
    try:
        with target.open(mode) as handle:
            handle.write(canonical(case) + b"\n")
    except FileExistsError as exc:
        raise CaseError(f"refusing to overwrite existing file: {target}") from exc


def import_case(source: str | Path, store: str | Path) -> Path:
    case = read_case(source)
    root = Path(store)
    root.mkdir(parents=True, exist_ok=True)
    target = root / (str(uuid.UUID(case["case_id"])) + ".json")
    write_case(target, case)
    return target


def replay(case: dict[str, Any], requests: list[dict[str, Any]]) -> list[Any]:
    validate_case(case)
    if len(requests) != len(case["events"]):
        raise ReplayError(f"interaction count mismatch: recorded={len(case['events'])}, requested={len(requests)}")
    outputs: list[Any] = []
    for seq, (event, request) in enumerate(zip(case["events"], requests, strict=True)):
        if not isinstance(request, dict):
            raise ReplayError(f"unsupported request at sequence {seq}")
        redacted, _ = _redact(request)
        if (request.get("boundary") != event["boundary"] or request.get("operation") != event["operation"]
                or fingerprint(redacted.get("request")) != event["request_sha256"]):
            raise ReplayError(f"divergence at sequence {seq}: boundary, operation, or request differs")
        outputs.append(event["response"])
    return outputs


def diff_cases(left: dict[str, Any], right: dict[str, Any]) -> dict[str, Any]:
    validate_case(left)
    validate_case(right)
    a, b = left["events"], right["events"]
    differences = []
    for i in range(max(len(a), len(b))):
        if i >= len(a):
            differences.append({"seq": i, "change": "inserted"})
        elif i >= len(b):
            differences.append({"seq": i, "change": "removed"})
        elif (a[i]["boundary"], a[i]["operation"], a[i]["request_sha256"], a[i]["response_sha256"]) != (b[i]["boundary"], b[i]["operation"], b[i]["request_sha256"], b[i]["response_sha256"]):
            differences.append({"seq": i, "change": "changed"})
    return {"equal": not differences, "first_divergence": differences[0]["seq"] if differences else None, "differences": differences}
