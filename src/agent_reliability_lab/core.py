"""Versioned JSON cases, conservative redaction, offline replay and deterministic diff."""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import tempfile
import uuid
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "arl-case/0.1"
MAX_CASE_BYTES = 1_048_576
MAX_INPUT_BYTES = 1_048_576
MAX_EVENT_COUNT = 1_000
MAX_VALUE_BYTES = 128_000
MAX_REDACTION_BYTES = 128_000
MAX_DEPTH = 20
SECRET_KEYS = re.compile(r"(authorization|api[_-]?key|token|password|secret|credential)", re.I)
BEARER = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]+")
MASKED_BEARER = re.compile(r"(?i)\bBearer\s+\[REDACTED\]")
SAFE_LABEL = re.compile(r"^[A-Za-z0-9_.:/-]{1,128}$")


class CaseError(ValueError):
    """Invalid, unsupported, or unsafe case input."""


class ReplayError(CaseError):
    """Recorded replay could not satisfy the requested interaction stream."""


def canonical(value: Any) -> bytes:
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                          allow_nan=False).encode("utf-8")
    except (TypeError, ValueError, RecursionError) as exc:
        raise CaseError("value is not canonical JSON") from exc


def fingerprint(value: Any) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


def _pairs_no_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise CaseError("duplicate JSON object key")
        result[key] = value
    return result


def _finite_float(value: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise CaseError("non-finite JSON number")
    return number


def _preflight_depth(raw: bytes) -> None:
    depth, in_string, escaped = 0, False, False
    for byte in raw:
        char = chr(byte)
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
        elif char == '"':
            in_string = True
        elif char in "[{":
            depth += 1
            if depth > MAX_DEPTH:
                raise CaseError("JSON nesting exceeds the maximum depth")
        elif char in "]}":
            depth -= 1
            if depth < 0:
                raise CaseError("malformed JSON structure")
    if in_string:
        raise CaseError("malformed or excessively nested JSON")


def loads_json(data: str | bytes, *, max_bytes: int = MAX_INPUT_BYTES) -> Any:
    raw = data.encode("utf-8") if isinstance(data, str) else data
    if len(raw) > max_bytes:
        raise CaseError(f"JSON input exceeds {max_bytes} bytes")
    _preflight_depth(raw)
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs_no_duplicates,
                          parse_constant=lambda _value: (_ for _ in ()).throw(CaseError("non-finite JSON number")),
                          parse_float=_finite_float)
    except CaseError:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError, ValueError) as exc:
        raise CaseError("invalid UTF-8 JSON input") from exc


def loads_case(data: str | bytes) -> dict[str, Any]:
    """Load one bounded case and apply the same strict validator used for imports."""
    obj = loads_json(data, max_bytes=MAX_CASE_BYTES)
    if not isinstance(obj, dict):
        raise CaseError("case root must be an object")
    validate_case(obj)
    return obj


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
    elif isinstance(value, float) and not math.isfinite(value):
        raise CaseError("non-finite numbers are not supported")
    elif not (value is None or isinstance(value, (str, int, float, bool))):
        raise CaseError("non-JSON value is not supported")


def _pointer_segment(value: str) -> str:
    return value.replace("~", "~0").replace("/", "~1")


def _redact(value: Any, path: str = "") -> tuple[Any, list[str]]:
    records: list[str] = []
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for key, child in value.items():
            child_path = f"{path}/{_pointer_segment(key)}"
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
        if redacted != value or MASKED_BEARER.search(value):
            records.append(path or "/")
        return redacted, records
    return value, records


def _safe_label(value: Any) -> bool:
    return isinstance(value, str) and bool(SAFE_LABEL.fullmatch(value)) and not BEARER.search(value)


def _case_body(case: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in case.items() if key != "integrity"}


def make_case(interactions: list[dict[str, Any]], *, source: str = "mock-fixture",
              provenance: str = "synthetic") -> dict[str, Any]:
    if not isinstance(interactions, list) or len(interactions) > MAX_EVENT_COUNT:
        raise CaseError(f"interactions must be an array of at most {MAX_EVENT_COUNT} items")
    if not _safe_label(source) or provenance not in ("synthetic", "recorded_mock"):
        raise CaseError("provenance labels must be short, safe identifiers")
    events: list[dict[str, Any]] = []
    redactions: list[str] = []
    for seq, item in enumerate(interactions):
        if not isinstance(item, dict) or set(item) != {"boundary", "operation", "request", "response"}:
            raise CaseError(f"interaction {seq} must contain exactly boundary, operation, request, response")
        boundary, operation = item["boundary"], item["operation"]
        if boundary not in ("model", "tool") or not _safe_label(operation):
            raise CaseError(f"interaction {seq} has an unsupported boundary or unsafe operation label")
        _depth(item["request"])
        _depth(item["response"])
        request, req_redactions = _redact(item["request"], f"/events/{seq}/request")
        response, res_redactions = _redact(item["response"], f"/events/{seq}/response")
        redactions.extend(req_redactions + res_redactions)
        events.append({
            "event_id": str(uuid.uuid4()), "seq": seq, "kind": "interaction",
            "boundary": boundary, "operation": operation, "request": request,
            "request_sha256": fingerprint(request), "response": response,
            "response_sha256": fingerprint(response),
        })
    body = {
        "schema_version": SCHEMA_VERSION, "case_id": str(uuid.uuid4()),
        "mode": "recorded_fixture", "provenance": {"kind": provenance, "source": source},
        "redaction": {"policy": "arl-safe-v1", "paths": redactions}, "events": events,
    }
    body["integrity"] = {"algorithm": "sha256", "digest": fingerprint(body)}
    validate_case(body)
    return body


def validate_case(case: dict[str, Any]) -> None:
    if not isinstance(case, dict):
        raise CaseError("case root must be an object")
    if len(canonical(case)) > MAX_CASE_BYTES:
        raise CaseError(f"case exceeds {MAX_CASE_BYTES} bytes")
    _depth(case)
    if set(case) != {"schema_version", "case_id", "mode", "provenance", "redaction", "events", "integrity"}:
        raise CaseError("case fields do not match arl-case/0.1")
    if case["schema_version"] != SCHEMA_VERSION:
        raise CaseError("unsupported case schema version")
    try:
        uuid.UUID(case["case_id"])
    except (ValueError, TypeError, AttributeError) as exc:
        raise CaseError("case_id must be a UUID") from exc
    if case["mode"] != "recorded_fixture":
        raise CaseError("only recorded_fixture cases are supported")
    provenance = case["provenance"]
    if (not isinstance(provenance, dict) or set(provenance) != {"kind", "source"}
            or provenance["kind"] not in ("synthetic", "recorded_mock")
            or not _safe_label(provenance["source"])):
        raise CaseError("invalid or unsafe provenance metadata")
    redaction = case["redaction"]
    if (not isinstance(redaction, dict) or set(redaction) != {"policy", "paths"}
            or redaction["policy"] != "arl-safe-v1" or not isinstance(redaction["paths"], list)
            or any(not isinstance(path, str) or len(path) > 512 for path in redaction["paths"])
            or len(canonical(redaction["paths"])) > MAX_REDACTION_BYTES):
        raise CaseError("invalid redaction metadata")
    events = case["events"]
    if not isinstance(events, list) or len(events) > MAX_EVENT_COUNT:
        raise CaseError("events must be a bounded array")
    ids: set[str] = set()
    expected_redactions: list[str] = []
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
            raise CaseError(f"unsupported event kind at sequence {seq}")
        if event["boundary"] not in ("model", "tool") or not _safe_label(event["operation"]):
            raise CaseError(f"unsupported boundary or unsafe operation at sequence {seq}")
        for field in ("request", "response"):
            value = event[field]
            _depth(value)
            if len(canonical(value)) > MAX_VALUE_BYTES:
                raise CaseError(f"event {seq} {field} exceeds {MAX_VALUE_BYTES} bytes")
            sanitized, paths = _redact(value, f"/events/{seq}/{field}")
            if sanitized != value:
                raise CaseError(f"event {seq} {field} contains unredacted sensitive content")
            expected_redactions.extend(paths)
            digest = event[field + "_sha256"]
            if not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest) or fingerprint(value) != digest:
                raise CaseError(f"event {seq} {field} digest mismatch")
    if redaction["paths"] != expected_redactions:
        raise CaseError("redaction metadata does not match redacted payloads")
    integrity = case["integrity"]
    if (not isinstance(integrity, dict) or set(integrity) != {"algorithm", "digest"}
            or integrity["algorithm"] != "sha256" or not isinstance(integrity["digest"], str)
            or not re.fullmatch(r"[a-f0-9]{64}", integrity["digest"])):
        raise CaseError("invalid integrity metadata")
    if integrity["digest"] != fingerprint(_case_body(case)):
        raise CaseError("case integrity digest mismatch")


def read_bounded_json(path: str | Path, *, max_bytes: int = MAX_INPUT_BYTES) -> Any:
    try:
        with Path(path).open("rb") as handle:
            data = handle.read(max_bytes + 1)
    except OSError as exc:
        raise CaseError("cannot read JSON input") from exc
    return loads_json(data, max_bytes=max_bytes)


def read_case(path: str | Path) -> dict[str, Any]:
    obj = read_bounded_json(path, max_bytes=MAX_CASE_BYTES)
    if not isinstance(obj, dict):
        raise CaseError("case root must be an object")
    validate_case(obj)
    return obj


def write_case(path: str | Path, case: dict[str, Any], *, overwrite: bool = False) -> None:
    validate_case(case)
    target = Path(path)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, raw_path = tempfile.mkstemp(prefix=".arl-case-", suffix=".tmp", dir=target.parent)
        temp = Path(raw_path)
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(canonical(case) + b"\n")
                handle.flush()
                os.fsync(handle.fileno())
            if overwrite:
                os.replace(temp, target)
            else:
                os.link(temp, target, follow_symlinks=False)
        finally:
            temp.unlink(missing_ok=True)
    except FileExistsError as exc:
        raise CaseError("refusing to overwrite existing output") from exc
    except OSError as exc:
        raise CaseError("cannot safely write case") from exc


def import_case(source: str | Path, store: str | Path) -> Path:
    case = read_case(source)
    root = Path(store)
    try:
        if root.is_symlink():
            raise CaseError("refusing symlink case store")
        root.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise CaseError("cannot create case store") from exc
    target = root / (str(uuid.UUID(case["case_id"])) + ".json")
    write_case(target, case)
    return target


def replay(case: dict[str, Any], requests: list[dict[str, Any]]) -> dict[str, Any]:
    validate_case(case)
    if not isinstance(requests, list):
        raise ReplayError("replay requests must be an array")
    if len(canonical(requests)) > MAX_INPUT_BYTES:
        raise ReplayError(f"replay requests exceed {MAX_INPUT_BYTES} bytes")
    if len(requests) != len(case["events"]):
        raise ReplayError(f"interaction count mismatch: recorded={len(case['events'])}, requested={len(requests)}")
    outputs: list[Any] = []
    normalized_paths: list[str] = []
    for seq, (event, request) in enumerate(zip(case["events"], requests, strict=True)):
        if not isinstance(request, dict) or set(request) != {"boundary", "operation", "request"}:
            raise ReplayError(f"request {seq} must contain exactly boundary, operation, request")
        if request["boundary"] not in ("model", "tool") or not _safe_label(request["operation"]):
            raise ReplayError(f"request {seq} has unsupported boundary or operation")
        _depth(request["request"])
        normalized, paths = _redact(request["request"], f"/events/{seq}/request")
        _depth(normalized)
        if len(canonical(normalized)) > MAX_VALUE_BYTES:
            raise ReplayError(f"request {seq} exceeds {MAX_VALUE_BYTES} bytes")
        if (request["boundary"] != event["boundary"] or request["operation"] != event["operation"]
                or fingerprint(normalized) != event["request_sha256"]):
            raise ReplayError(f"divergence at sequence {seq}")
        outputs.append(event["response"])
        normalized_paths.extend(path for path in paths if path not in normalized_paths)
    return {
        "responses": outputs,
        "match_semantics": ("redacted credential fields were normalized to placeholders; their original values were not compared"
                            if normalized_paths else "canonical JSON request match"),
        "normalized_fields": normalized_paths,
        "network_used": False,
        "mode": "recorded-response-only",
    }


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
