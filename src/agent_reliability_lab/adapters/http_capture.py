"""Explicit local-only OpenAI-compatible HTTP and registered-tool capture.

This module observes a synchronous HTTP call to a literal loopback address and
explicitly invoked Python tool handlers. Captured values remain inert data;
replay never enters this module or calls these handlers.
"""
from __future__ import annotations

import http.client
import inspect
import ipaddress
import json
import re
import socket
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

from ..core import CaseError, MAX_VALUE_BYTES, canonical, loads_json, make_case

MAX_TIMEOUT_SECONDS = 30.0
MAX_HTTP_RESPONSE_BYTES = MAX_VALUE_BYTES
_TOOL_LABEL = re.compile(r"^[A-Za-z0-9_.:/-]{1,128}$")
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


def _json_copy(value: Any, label: str) -> Any:
    raw = canonical(value)
    if len(raw) > MAX_VALUE_BYTES:
        raise CaseError(f"{label} exceeds the {MAX_VALUE_BYTES} byte limit")
    return loads_json(raw, max_bytes=MAX_VALUE_BYTES)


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
    """Collect explicitly observed local HTTP and caller-invoked tool events."""

    def __init__(self, *, source: str = "local-openai-http"):
        if not isinstance(source, str) or not _TOOL_LABEL.fullmatch(source):
            raise CaseError("capture source must be a safe identifier")
        self.source = source
        self._interactions: list[dict[str, Any]] = []

    @property
    def interactions(self) -> int:
        return len(self._interactions)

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
        request_bytes = canonical(request_copy)
        if api_key is not None and (
            not isinstance(api_key, str) or not api_key or len(api_key) > 4096
            or "\r" in api_key or "\n" in api_key
        ):
            raise CaseError("API key is invalid")
        headers = {"Accept": "application/json", "Content-Type": "application/json"}
        if api_key is not None:
            headers["Authorization"] = "Bearer " + api_key

        result: ModelResult
        connection = http.client.HTTPConnection(host, port, timeout=timeout_value)
        try:
            connection.request("POST", path, body=request_bytes, headers=headers)
            response = connection.getresponse()
            raw = response.read(MAX_HTTP_RESPONSE_BYTES + 1)
            if len(raw) > MAX_HTTP_RESPONSE_BYTES:
                raise CaseError("HTTP response exceeds the 128000 byte limit")
            content_type = response.getheader("Content-Type", "").split(";", 1)[0].strip().lower()
            if content_type != "application/json" and not content_type.endswith("+json"):
                raise CaseError("HTTP response is not JSON; response was not captured")
            body = loads_json(raw, max_bytes=MAX_HTTP_RESPONSE_BYTES)
            if not isinstance(body, dict):
                raise CaseError("HTTP response must be a JSON object")
            status = response.status
            if 200 <= status < 300 and not isinstance(body.get("choices"), list):
                raise CaseError("successful response is not a supported chat completion")
            result = ModelResult(status=status, body=body, error_kind=None)
            recorded_response = {"status": status, "body": body}
        except (socket.timeout, TimeoutError):
            result = ModelResult(status=None, body=None, error_kind="timeout")
            recorded_response = {"transport_error": {"kind": "timeout"}}
        except (OSError, http.client.HTTPException):
            result = ModelResult(status=None, body=None, error_kind="connection_error")
            recorded_response = {"transport_error": {"kind": "connection_error"}}
        finally:
            connection.close()

        self._interactions.append({
            "boundary": "model",
            "operation": "chat.completions",
            "request": {"endpoint": path, "body": request_copy},
            "response": recorded_response,
        })
        return result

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

        handler = registry.get(name) if isinstance(registry, Mapping) else None
        if not callable(handler):
            response = {"error": {"kind": "unsupported_tool"}}
            result = ToolResult(value=None, error_kind="unsupported_tool")
        else:
            try:
                value = handler(_json_copy(arguments_copy, "tool arguments"))
                if inspect.isawaitable(value):
                    close = getattr(value, "close", None)
                    if callable(close):
                        close()
                    response = {"error": {"kind": "unsupported_async"}}
                    result = ToolResult(value=None, error_kind="unsupported_async")
                else:
                    value = _json_copy(value, "tool result")
                    response = {"result": value}
                    result = ToolResult(value=value, error_kind=None)
            except Exception as exc:
                exception_type = type(exc).__name__
                if not re.fullmatch(r"[A-Za-z0-9_]{1,64}", exception_type):
                    exception_type = "Exception"
                response = {"error": {"kind": "tool_exception", "type": exception_type}}
                result = ToolResult(value=None, error_kind="tool_exception")

        self._interactions.append({
            "boundary": "tool", "operation": name,
            "request": arguments_copy, "response": response,
        })
        return result

    def to_case(self) -> dict[str, Any]:
        if not self._interactions:
            raise CaseError("capture session has no observed interactions")
        return make_case(self._interactions, source=self.source, provenance="recorded_mock")
