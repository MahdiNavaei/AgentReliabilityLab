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
from agent_reliability_lab.core import CaseError, MAX_EVENT_COUNT, canonical, replay, validate_case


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
        self.assertIsNotNone(result.body)
        result.body["choices"][0]["message"]["content"] = "caller mutation"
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
        tool.value["api_key"] = "test_secret"
        tool.value["status"] = "caller mutation"
        self.assertEqual(called, [{"order_id": "DEMO-104", "api_key": "argument-secret"}])

        retained = canonical(session._interactions).decode("utf-8")
        for secret in ("loopback-key", "request-secret", "tool-secret", "argument-secret", "test_secret", "caller mutation"):
            self.assertNotIn(secret, retained, "session must not retain secrets or caller mutations")
        case = session.to_case()
        validate_case(case)
        self.assertEqual(case["provenance"], {"kind": "recorded_mock", "source": "local-capture-deterministic-mock"})
        self.assertIn("/events/0/request/body/messages/0/content", case["redaction"]["paths"])
        self.assertIn("/events/1/request/api_key", case["redaction"]["paths"])
        self.assertIn("/events/1/response/result/token", case["redaction"]["paths"])
        self.assertEqual([event["boundary"] for event in case["events"]], ["model", "tool"])
        self.assertEqual(case["events"][0]["operation"], "chat.completions")
        self.assertEqual(case["events"][0]["response"]["status"], 200)
        self.assertEqual(case["events"][0]["response"]["body"]["choices"][0]["finish_reason"], "tool_calls")
        self.assertIsNone(case["events"][0]["response"]["body"]["choices"][0]["message"]["content"])
        self.assertEqual(case["events"][1]["response"]["result"]["status"], "shipped")
        validate_case(case)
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
            oversized = session.chat_completion(
                self.endpoint, {"model": "mock-model", "messages": []},
            )
            self.assertEqual(oversized.error_kind, "response_too_large")
            self.assertEqual(session.to_case()["events"][0]["response"],
                             {"capture_error": {"kind": "response_too_large"}})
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
        thread_results = []
        thread = threading.Thread(target=lambda: thread_results.append(
            session.invoke_tool("after_exception", {}, {
                "after_exception": lambda _arguments: {"ok": True},
            })
        ))
        thread.start()
        thread.join(timeout=2)
        self.assertFalse(thread.is_alive(), "capture guard should be released for waiting threads")
        self.assertIsNone(thread_results[0].error_kind)
        case = session.to_case()
        self.assertEqual(case["events"][0]["response"]["error"]["kind"], "unsupported_tool")
        self.assertEqual(case["events"][1]["response"]["error"], {"kind": "tool_exception", "type": "RuntimeError"})
        self.assertEqual(case["events"][2]["response"]["result"], {"ok": True})
        self.assertNotIn("secret exception contents", canonical(case).decode("utf-8"))
        validate_case(case)

    def test_async_tool_result_is_explicitly_unsupported(self):
        session = CaptureSession()
        async def async_handler(_arguments):
            return {"ok": True}
        result = session.invoke_tool("async_tool", {}, {"async_tool": async_handler})
        self.assertEqual(result.error_kind, "unsupported_async")
        self.assertEqual(session.to_case()["events"][0]["response"]["error"]["kind"], "unsupported_async")


    def test_event_capacity_rejects_before_the_next_handler_effect(self):
        session = CaptureSession(max_events=2)
        with self.assertRaises(AttributeError):
            session.max_events = 10_000
        with self.assertRaises(AttributeError):
            session.source = "changed"
        with self.assertRaises(AttributeError):
            session.observation = "attested_live_inference"
        effects = []
        def handler(arguments):
            effects.append(arguments)
            return {"ok": True}
        for index in range(2):
            self.assertIsNone(session.invoke_tool("small", {"index": index}, {"small": handler}).error_kind)
        with self.assertRaisesRegex(CaseError, "no side effect invoked"):
            session.invoke_tool("small", {"index": 2}, {"small": handler})
        self.assertEqual(len(effects), 2)
        self.assertEqual(session.interactions, 2)
        validate_case(session.to_case())

    def test_aggregate_capacity_blocks_side_effects_before_overflow(self):
        session = CaptureSession()
        effects = []
        def handler(arguments):
            effects.append(arguments["index"])
            return {"value": "x" * 60_000}
        while session.blocked_reason is None:
            try:
                session.invoke_tool("bulk", {"index": len(effects)}, {"bulk": handler})
            except CaseError as exc:
                self.assertIn("aggregate capture capacity exhausted", str(exc))
                break
        count = len(effects)
        self.assertGreater(count, 0)
        with self.assertRaisesRegex(CaseError, "session is blocked"):
            session.invoke_tool("bulk", {"index": count}, {"bulk": handler})
        self.assertEqual(len(effects), count)
        case = session.to_case()
        validate_case(case)
        self.assertLessEqual(len(canonical(case)), 1_048_576)
        self.assertEqual(session.blocked_reason, "aggregate capture capacity exhausted")

    def test_oversized_tool_result_is_marked_and_blocks_future_effects(self):
        session = CaptureSession()
        effects = []
        def oversized(_arguments):
            effects.append("first")
            return {"value": "x" * 128_100}
        result = session.invoke_tool("oversized", {}, {"oversized": oversized})
        self.assertEqual(result.error_kind, "tool_result_too_large")
        self.assertEqual(session.to_case()["events"][0]["response"],
                         {"capture_error": {"kind": "tool_result_too_large"}})
        with self.assertRaisesRegex(CaseError, "session is blocked"):
            session.invoke_tool("oversized", {}, {"oversized": oversized})
        self.assertEqual(effects, ["first"])

    def test_observation_provenance_is_explicit_but_not_attested(self):
        declared = CaptureSession(observation="caller_declared_local_inference")
        declared.invoke_tool("ok", {}, {"ok": lambda _a: {"value": True}})
        case = declared.to_case()
        self.assertEqual(case["provenance"], {
            "kind": "recorded_mock",
            "source": "local-capture-caller-declared-inference",
        })
        with self.assertRaisesRegex(CaseError, "observation"):
            CaptureSession(observation="attested_live_inference")


    def test_reentrant_tool_capture_is_rejected_before_inner_effect(self):
        session = CaptureSession(max_events=1)
        effects = []
        def inner(_arguments):
            effects.append("inner")
            return {"result": "must not run"}
        def outer(_arguments):
            effects.append("outer")
            return session.invoke_tool("inner", {}, {"inner": inner}).value
        result = session.invoke_tool("outer", {}, {"outer": outer})
        self.assertEqual(result.error_kind, "tool_exception")
        self.assertEqual(effects, ["outer"])
        self.assertEqual(session.interactions, 1)
        case = session.to_case()
        validate_case(case)
        self.assertEqual(case["events"][0]["operation"], "outer")
        self.assertEqual(case["events"][0]["response"]["error"]["kind"], "tool_exception")

if __name__ == "__main__":
    unittest.main()
