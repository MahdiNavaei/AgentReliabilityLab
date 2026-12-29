"""Tests for explicit loopback OpenAI-compatible HTTP and tool capture."""
from __future__ import annotations

import json
import os
import socket
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

from agent_reliability_lab.adapters.http_capture import CAPABILITIES, CaptureSession
from agent_reliability_lab.core import CaseError, canonical, replay, validate_case


class _DeterministicHandler(BaseHTTPRequestHandler):
    received_body = None
    received_authorization = None

    def log_message(self, _format, *args):
        return

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        type(self).received_body = json.loads(self.rfile.read(length))
        type(self).received_authorization = self.headers.get("Authorization")
        if type(self).received_body.get("model") == "force-http-error":
            status, value = 503, {"error": {"message": "synthetic unavailable"}}
        else:
            status, value = 200, {
                "id": "chatcmpl_mock_001",
                "object": "chat.completion",
                "choices": [{
                    "index": 0,
                    "message": {
                        "role": "assistant",
                        "content": None,
                        "tool_calls": [{
                            "id": "call_mock_001",
                            "type": "function",
                            "function": {"name": "lookup_order", "arguments": json.dumps({"order_id": "DEMO-104"})},
                        }],
                    },
                    "finish_reason": "tool_calls",
                }],
                "usage": {"prompt_tokens": 12, "completion_tokens": 8, "total_tokens": 20},
            }
        raw = json.dumps(value).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)



_original_do_post = _DeterministicHandler.do_POST


def _oversized_response(self):
    length = int(self.headers.get("Content-Length", "0"))
    self.rfile.read(length)
    raw = b'{"choices":[],"padding":"' + b"x" * 128_100 + b'"}'
    self.send_response(200)
    self.send_header("Content-Type", "application/json")
    self.send_header("Content-Length", str(len(raw)))
    self.end_headers()
    self.wfile.write(raw)


class HttpCaptureTests(unittest.TestCase):
    def setUp(self):
        _DeterministicHandler.received_body = None
        _DeterministicHandler.received_authorization = None
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), _DeterministicHandler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.endpoint = f"http://127.0.0.1:{self.server.server_port}/v1/chat/completions"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)

    def test_real_local_http_request_and_explicit_tool_are_captured_in_order(self):
        session = CaptureSession()
        payload = {
            "model": "mock-model",
            "messages": [{"role": "user", "content": "Bearer request-secret"}],
            "tools": [{"type": "function", "function": {"name": "lookup_order"}}],
        }
        with patch.dict(os.environ, {"HTTP_PROXY": "http://192.0.2.8:3128", "http_proxy": "http://192.0.2.8:3128"}):
            result = session.chat_completion(self.endpoint, payload, api_key="loopback-key")
        self.assertEqual(result.status, 200)
        self.assertIsNone(result.error_kind)
        self.assertEqual(_DeterministicHandler.received_body["model"], "mock-model")
        self.assertEqual(_DeterministicHandler.received_authorization, "Bearer loopback-key")

        called = []
        def lookup(arguments):
            called.append(arguments.copy())
            return {"status": "shipped", "token": "tool-secret"}

        tool = session.invoke_tool(
            "lookup_order", {"order_id": "DEMO-104", "api_key": "argument-secret"},
            {"lookup_order": lookup},
        )
        self.assertIsNone(tool.error_kind)
        self.assertEqual(tool.value["status"], "shipped")
        self.assertEqual(called, [{"order_id": "DEMO-104", "api_key": "argument-secret"}])

        case = session.to_case()
        validate_case(case)
        self.assertEqual(case["provenance"], {"kind": "recorded_mock", "source": "local-openai-http"})
        self.assertEqual([event["boundary"] for event in case["events"]], ["model", "tool"])
        self.assertEqual(case["events"][0]["operation"], "chat.completions")
        self.assertEqual(case["events"][0]["response"]["status"], 200)
        self.assertEqual(case["events"][0]["response"]["body"]["choices"][0]["finish_reason"], "tool_calls")
        self.assertEqual(case["events"][1]["response"]["result"]["status"], "shipped")
        encoded = canonical(case).decode("utf-8")
        for secret in ("loopback-key", "request-secret", "tool-secret", "argument-secret"):
            self.assertNotIn(secret, encoded)

        requests = [{"boundary": event["boundary"], "operation": event["operation"], "request": event["request"]}
                    for event in case["events"]]
        with patch("socket.create_connection", side_effect=AssertionError("replay attempted network")) as tripwire:
            replayed = replay(case, requests)
            tripwire.assert_not_called()
        self.assertFalse(replayed["network_used"])
        self.assertEqual(replayed["responses"][0]["status"], 200)
        self.assertEqual(len(called), 1, "replay must not invoke the captured tool handler")

    def test_http_error_and_transport_failure_are_observed_without_secret_messages(self):
        session = CaptureSession()
        result = session.chat_completion(
            self.endpoint,
            {"model": "force-http-error", "messages": [{"role": "user", "content": "hello"}]},
        )
        self.assertEqual(result.status, 503)
        self.assertEqual(result.body["error"]["message"], "synthetic unavailable")
        self.assertIsNone(result.error_kind)

        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        failed = CaptureSession()
        failure = failed.chat_completion(
            self.endpoint,
            {"model": "mock-model", "messages": [{"role": "user", "content": "hello"}]},
            timeout=0.2,
        )
        self.assertEqual(failure.error_kind, "connection_error")
        case = failed.to_case()
        self.assertEqual(case["events"][0]["response"], {"transport_error": {"kind": "connection_error"}})

    def test_payload_and_response_sizes_are_bounded(self):
        session = CaptureSession()
        with self.assertRaisesRegex(CaseError, "request exceeds"):
            session.chat_completion(
                self.endpoint,
                {"model": "mock-model", "messages": [], "metadata": {"note": "x" * 128_100}},
            )
        self.assertIsNone(_DeterministicHandler.received_body)

        _DeterministicHandler.do_POST = _oversized_response
        try:
            with self.assertRaisesRegex(CaseError, "HTTP response exceeds"):
                session.chat_completion(
                    self.endpoint, {"model": "mock-model", "messages": []},
                )
        finally:
            _DeterministicHandler.do_POST = _original_do_post


    def test_streaming_and_non_loopback_targets_are_rejected_before_connecting(self):
        session = CaptureSession()
        with self.assertRaisesRegex(CaseError, "streaming"):
            session.chat_completion(self.endpoint, {"model": "mock-model", "messages": [], "stream": True})
        with self.assertRaisesRegex(CaseError, "external network"):
            session.chat_completion(
                "http://192.0.2.4:8080/v1/chat/completions",
                {"model": "mock-model", "messages": []},
            )
        with self.assertRaisesRegex(CaseError, "literal loopback"):
            session.chat_completion(
                "http://example.com:8080/v1/chat/completions",
                {"model": "mock-model", "messages": []},
            )
        self.assertFalse(CAPABILITIES["streaming"])
        self.assertFalse(CAPABILITIES["async"])
        self.assertFalse(CAPABILITIES["automatic_tool_execution"])

    def test_unknown_tools_and_handler_exceptions_are_recorded_as_data(self):
        session = CaptureSession()
        self.assertEqual(session.invoke_tool("missing_tool", {}, {}).error_kind, "unsupported_tool")
        def raises(_arguments):
            raise RuntimeError("secret exception contents")
        self.assertEqual(session.invoke_tool("failing_tool", {}, {"failing_tool": raises}).error_kind, "tool_exception")
        case = session.to_case()
        self.assertEqual(case["events"][0]["response"]["error"]["kind"], "unsupported_tool")
        self.assertEqual(case["events"][1]["response"]["error"], {"kind": "tool_exception", "type": "RuntimeError"})
        self.assertNotIn("secret exception contents", canonical(case).decode("utf-8"))

    def test_async_tool_result_is_explicitly_unsupported(self):
        session = CaptureSession()
        async def async_handler(_arguments):
            return {"ok": True}
        result = session.invoke_tool("async_tool", {}, {"async_tool": async_handler})
        self.assertEqual(result.error_kind, "unsupported_async")
        self.assertEqual(session.to_case()["events"][0]["response"]["error"]["kind"], "unsupported_async")


if __name__ == "__main__":
    unittest.main()
