"""Explicit local-only OpenAI-compatible HTTP and registered-tool capture.

Captured values are redacted before being retained by a session. Replay never
enters this module or invokes the network or a captured handler.
"""
from __future__ import annotations

import http.client
from contextlib import contextmanager
import inspect
import ipaddress
import re
import socket
import threading
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

from ..core import (
    CaseError,
    MAX_CASE_BYTES,
    MAX_EVENT_COUNT,
    MAX_REDACTION_BYTES,
    MAX_VALUE_BYTES,
    _depth,
    _redact,
    canonical,
    loads_json,
    fingerprint,
    make_case,
)

MAX_TIMEOUT_SECONDS = 30.0
MAX_HTTP_RESPONSE_BYTES = MAX_VALUE_BYTES - 512
MAX_TOOL_RESULT_BYTES = MAX_VALUE_BYTES - 512
_CAPTURE_CASE_OVERHEAD = 8192
_EVENT_ENVELOPE_RESERVE = 2048
_TOOL_LABEL = re.compile(r"^[A-Za-z0-9_.:/-]{1,128}$")
_OBSERVATION_SOURCE = {
    "deterministic_mock": "local-capture-deterministic-mock",
    "caller_declared_local_inference": "local-capture-caller-declared-inference",
}
CAPABILITIES = {
    "transport": "synchronous HTTP/1.1",
    "openai_compatible": "chat completions only",
    "loopback_only": True,
    "streaming": False,
    "async": False,
    "automatic_tool_execution": False,
    "ambient_proxy": False,
}


@dataclass(frozen=True)
class ModelResult:
    status: int | None
    body: dict[str, Any] | None
    error_kind: str | None


@dataclass(frozen=True)
class ToolResult:
    value: Any | None
    error_kind: str | None


def _json_copy(value: Any, label: str, max_bytes: int = MAX_VALUE_BYTES) -> Any:
    raw = canonical(value)
    if len(raw) > max_bytes:
        raise CaseError(f"{label} exceeds the {max_bytes} byte limit")
    return loads_json(raw, max_bytes=max_bytes)


def _path_delta(current_count: int, paths: list[str]) -> int:
    if not paths:
        return 0
    token_bytes = sum(len(canonical(path)) for path in paths)
    commas = len(paths) if current_count else len(paths) - 1
    return token_bytes + commas


def _local_endpoint(endpoint: str) -> tuple[str, int, str]:
    if not isinstance(endpoint, str) or len(endpoint) > 2048:
        raise CaseError("endpoint must be a bounded loopback HTTP URL")
    try:
        parts = urlsplit(endpoint)
        host = parts.hostname
        port = parts.port
    except ValueError as exc:
        raise CaseError("endpoint is malformed") from exc
    if (parts.scheme != "http" or host is None or port is None or port == 0
            or parts.username is not None or parts.password is not None
            or parts.query or parts.fragment or parts.path != "/v1/chat/completions"):
        raise CaseError("endpoint must be http://<loopback>:<port>/v1/chat/completions")
    try:
        address = ipaddress.ip_address(host)
    except ValueError as exc:
        raise CaseError("endpoint host must be a literal loopback IP address") from exc
    if not address.is_loopback:
        raise CaseError("external network endpoints are disabled")
    return host, port, parts.path


def _timeout(value: Any) -> float:
    if type(value) not in (int, float) or not 0 < value <= MAX_TIMEOUT_SECONDS:
        raise CaseError(f"timeout must be between 0 and {MAX_TIMEOUT_SECONDS:g} seconds")
    return float(value)


class CaptureSession:
    """Collect ordered local HTTP and explicitly selected tool interactions.

    `observation` is a caller declaration, not provider attestation. The case
    envelope remains recorded_mock for both choices to preserve arl-case/0.1.
    """

    def __init__(
        self,
        *,
        observation: str = "deterministic_mock",
        max_events: int = MAX_EVENT_COUNT,
    ):
        if not isinstance(observation, str) or observation not in _OBSERVATION_SOURCE:
            raise CaseError("observation must be deterministic_mock or caller_declared_local_inference")
        if type(max_events) is not int or not 1 <= max_events <= MAX_EVENT_COUNT:
            raise CaseError(f"max_events must be between 1 and {MAX_EVENT_COUNT}")
        self._observation = observation
        self._source = _OBSERVATION_SOURCE[observation]
        self._max_events = max_events
        self._interactions: list[dict[str, Any]] = []
        self._redaction_paths: list[str] = []
        self._redaction_bytes = 2
        self._payload_bytes = _CAPTURE_CASE_OVERHEAD
        self._blocked_reason: str | None = None
        self._lock = threading.RLock()
        self._capture_local = threading.local()

    @property
    def observation(self) -> str:
        return self._observation

    @property
    def source(self) -> str:
        return self._source

    @property
    def max_events(self) -> int:
        return self._max_events

    @property
    def interactions(self) -> int:
        with self._lock:
            return len(self._interactions)

    @property
    def blocked_reason(self) -> str | None:
        with self._lock:
            return self._blocked_reason

    @contextmanager
    def _capture_guard(self):
        if getattr(self._capture_local, "active", False):
            raise CaseError("reentrant capture is unsupported; no side effect invoked")
        with self._lock:
            if getattr(self._capture_local, "active", False):
                raise CaseError("reentrant capture is unsupported; no side effect invoked")
            self._capture_local.active = True
            try:
                yield
            finally:
                self._capture_local.active = False

    def _reject_before_effect(self, reason: str) -> None:
        self._blocked_reason = reason
        raise CaseError(f"{reason}; no side effect invoked")

    def _preflight(self, request: Any) -> tuple[int, Any, list[str], int]:
        if self._blocked_reason is not None:
            raise CaseError(
                "capture session is blocked: " + self._blocked_reason + "; no side effect invoked"
            )
        seq = len(self._interactions)
        if seq >= self.max_events:
            self._reject_before_effect("capture event limit reached")
        normalized, request_paths = _redact(request, f"/events/{seq}/request")
        request_bytes = canonical(normalized)
        if len(request_bytes) > MAX_VALUE_BYTES:
            self._reject_before_effect("request payload exceeds capture limit")
        try:
            _depth({"events": [{"request": normalized, "response": {}}]})
        except CaseError:
            self._reject_before_effect("request nesting exceeds case limit")
        if self._redaction_bytes + _path_delta(len(self._redaction_paths), request_paths) > MAX_REDACTION_BYTES:
            self._reject_before_effect("redaction metadata capacity exhausted")
        # Reserve the maximum response payload, full remaining redaction budget,
        # event envelope, and case envelope before any HTTP or tool side effect.
        if (self._payload_bytes + len(request_bytes) + MAX_VALUE_BYTES
                + _EVENT_ENVELOPE_RESERVE + MAX_REDACTION_BYTES > MAX_CASE_BYTES):
            self._reject_before_effect("aggregate capture capacity exhausted")
        return seq, normalized, request_paths, len(request_bytes)

    @staticmethod
    def _event_overhead(seq: int, boundary: str, operation: str, request: Any, response: Any) -> int:
        event = {
            "event_id": "00000000-0000-4000-8000-000000000000",
            "seq": seq,
            "kind": "interaction",
            "boundary": boundary,
            "operation": operation,
            "request": request,
            "request_sha256": "0" * 64,
            "response": response,
            "response_sha256": "0" * 64,
        }
        return len(canonical(event)) - len(canonical(request)) - len(canonical(response)) + 1

    def _finish_event(
        self,
        seq: int,
        boundary: str,
        operation: str,
        request: Any,
        request_paths: list[str],
        request_size: int,
        response: Any,
        *,
        block_after: str | None = None,
    ) -> tuple[Any, str | None]:
        response_paths: list[str] = []
        error_kind = block_after
        try:
            normalized_response, response_paths = _redact(response, f"/events/{seq}/response")
            response_size = len(canonical(normalized_response))
            if response_size > MAX_VALUE_BYTES:
                raise CaseError("response payload exceeds case limit")
            _depth({"events": [{"request": request, "response": normalized_response}]})
        except CaseError:
            normalized_response = {"capture_error": {"kind": block_after or "response_over_limit"}}
            response_paths = []
            response_size = len(canonical(normalized_response))
            error_kind = block_after or "response_over_limit"

        all_paths = self._redaction_paths + request_paths + response_paths
        redaction_size = len(canonical(all_paths))
        if redaction_size > MAX_REDACTION_BYTES:
            normalized_response = {"capture_error": {"kind": "redaction_metadata_limit"}}
            response_paths = []
            all_paths = self._redaction_paths + request_paths
            redaction_size = len(canonical(all_paths))
            response_size = len(canonical(normalized_response))
            error_kind = "redaction_metadata_limit"

        envelope_size = self._event_overhead(seq, boundary, operation, request, normalized_response)
        if self._payload_bytes + request_size + response_size + envelope_size + redaction_size > MAX_CASE_BYTES:
            normalized_response = {"capture_error": {"kind": "aggregate_limit_after_call"}}
            response_paths = []
            all_paths = self._redaction_paths + request_paths
            redaction_size = len(canonical(all_paths))
            response_size = len(canonical(normalized_response))
            envelope_size = self._event_overhead(seq, boundary, operation, request, normalized_response)
            error_kind = "aggregate_limit_after_call"

        self._interactions.append({
            "boundary": boundary,
            "operation": operation,
            "request": request,
            "response": normalized_response,
        })
        self._redaction_paths = all_paths
        self._redaction_bytes = redaction_size
        self._payload_bytes += request_size + response_size + envelope_size
        if error_kind in ("response_too_large", "tool_result_too_large",
                          "response_over_limit", "redaction_metadata_limit",
                          "aggregate_limit_after_call"):
            self._blocked_reason = error_kind
        return normalized_response, error_kind

    def chat_completion(
        self,
        endpoint: str,
        request: dict[str, Any],
        *,
        api_key: str | None = None,
        timeout: float = 5.0,
    ) -> ModelResult:
        host, port, path = _local_endpoint(endpoint)
        timeout_value = _timeout(timeout)
        request_copy = _json_copy(request, "request")
        if not isinstance(request_copy, dict) or not isinstance(request_copy.get("model"), str) or not isinstance(request_copy.get("messages"), list):
            raise CaseError("chat completion request must contain model and messages")
        if request_copy.get("stream") is True:
            raise CaseError("streaming chat completions are not supported")
        if api_key is not None and (
            not isinstance(api_key, str) or not api_key or len(api_key) > 4096
            or "\r" in api_key or "\n" in api_key
        ):
            raise CaseError("API key is invalid")

        with self._capture_guard():
            seq, stored_request, request_paths, request_size = self._preflight(
                {"endpoint": path, "body": request_copy}
            )
            request_bytes = canonical(request_copy)
            headers = {"Accept": "application/json", "Content-Type": "application/json"}
            if api_key is not None:
                headers["Authorization"] = "Bearer " + api_key

            connection = http.client.HTTPConnection(host, port, timeout=timeout_value)
            status: int | None = None
            result: ModelResult
            recorded_response: dict[str, Any]
            block_after: str | None = None
            try:
                connection.request("POST", path, body=request_bytes, headers=headers)
                response = connection.getresponse()
                status = response.status
                raw = response.read(MAX_HTTP_RESPONSE_BYTES + 1)
                if len(raw) > MAX_HTTP_RESPONSE_BYTES:
                    result = ModelResult(status=status, body=None, error_kind="response_too_large")
                    recorded_response = {"capture_error": {"kind": "response_too_large"}}
                    block_after = "response_too_large"
                else:
                    content_type = response.getheader("Content-Type", "").split(";", 1)[0].strip().lower()
                    if content_type != "application/json" and not content_type.endswith("+json"):
                        result = ModelResult(status=status, body=None, error_kind="unsupported_content_type")
                        recorded_response = {"capture_error": {"kind": "unsupported_content_type"}}
                    else:
                        body = loads_json(raw, max_bytes=MAX_HTTP_RESPONSE_BYTES)
                        if not isinstance(body, dict) or (200 <= status < 300 and not isinstance(body.get("choices"), list)):
                            result = ModelResult(status=status, body=None, error_kind="unsupported_response")
                            recorded_response = {"capture_error": {"kind": "unsupported_response"}}
                        else:
                            result = ModelResult(status=status, body=body, error_kind=None)
                            recorded_response = {"status": status, "body": body}
            except (socket.timeout, TimeoutError):
                result = ModelResult(status=None, body=None, error_kind="timeout")
                recorded_response = {"transport_error": {"kind": "timeout"}}
            except (OSError, http.client.HTTPException):
                result = ModelResult(status=None, body=None, error_kind="connection_error")
                recorded_response = {"transport_error": {"kind": "connection_error"}}
            except CaseError:
                result = ModelResult(status=status, body=None, error_kind="invalid_response_json")
                recorded_response = {"capture_error": {"kind": "invalid_response_json"}}
            finally:
                connection.close()

            stored_response, finish_error = self._finish_event(
                seq, "model", "chat.completions", stored_request, request_paths,
                request_size, recorded_response, block_after=block_after,
            )
            if finish_error is not None:
                return ModelResult(status=status, body=None, error_kind=finish_error)
            if "body" in stored_response:
                return ModelResult(status=status, body=_json_copy(stored_response["body"], "captured response"), error_kind=None)
            if "transport_error" in stored_response:
                return ModelResult(status=None, body=None, error_kind=stored_response["transport_error"]["kind"])
            return ModelResult(
                status=status, body=None,
                error_kind=stored_response.get("capture_error", {}).get("kind", "unsupported_response"),
            )

    def invoke_tool(
        self,
        name: str,
        arguments: dict[str, Any],
        registry: Mapping[str, Callable[[dict[str, Any]], Any]],
    ) -> ToolResult:
        if not isinstance(name, str) or not _TOOL_LABEL.fullmatch(name):
            raise CaseError("tool name must be a safe identifier")
        arguments_copy = _json_copy(arguments, "tool arguments")
        if not isinstance(arguments_copy, dict):
            raise CaseError("tool arguments must be an object")

        with self._capture_guard():
            seq, stored_request, request_paths, request_size = self._preflight(arguments_copy)
            handler = registry.get(name) if isinstance(registry, Mapping) else None
            response: dict[str, Any]
            result_error: str | None = None
            block_after: str | None = None
            value: Any = None
            if not callable(handler):
                response = {"error": {"kind": "unsupported_tool"}}
                result_error = "unsupported_tool"
            else:
                try:
                    raw_value = handler(_json_copy(arguments_copy, "tool arguments"))
                except Exception as exc:
                    exception_type = type(exc).__name__
                    if not re.fullmatch(r"[A-Za-z0-9_]{1,64}", exception_type):
                        exception_type = "Exception"
                    response = {"error": {"kind": "tool_exception", "type": exception_type}}
                    result_error = "tool_exception"
                else:
                    if inspect.isawaitable(raw_value):
                        close = getattr(raw_value, "close", None)
                        if callable(close):
                            close()
                        response = {"error": {"kind": "unsupported_async"}}
                        result_error = "unsupported_async"
                    else:
                        try:
                            value = _json_copy(raw_value, "tool result", MAX_TOOL_RESULT_BYTES)
                            response = {"result": value}
                        except CaseError:
                            response = {"capture_error": {"kind": "tool_result_too_large"}}
                            result_error = "tool_result_too_large"
                            block_after = "tool_result_too_large"

            stored_response, finish_error = self._finish_event(
                seq, "tool", name, stored_request, request_paths,
                request_size, response, block_after=block_after,
            )
            if finish_error is not None:
                return ToolResult(value=None, error_kind=finish_error)
            if "result" in stored_response:
                return ToolResult(value=_json_copy(stored_response["result"], "captured tool result"), error_kind=None)
            if "error" in stored_response:
                return ToolResult(value=None, error_kind=stored_response["error"]["kind"])
            return ToolResult(value=None, error_kind=stored_response["capture_error"]["kind"])

    def to_case(self) -> dict[str, Any]:
        with self._lock:
            if not self._interactions:
                raise CaseError("capture session has no observed interactions")
            case = make_case(self._interactions, source=self.source, provenance="recorded_mock")
            case["redaction"]["paths"] = list(self._redaction_paths)
            case["integrity"]["digest"] = fingerprint({
                key: value for key, value in case.items() if key != "integrity"
            })
            return case
