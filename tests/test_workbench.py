"""API contract and local-origin security tests for the workbench."""
import http.client
import json
import tempfile
import threading
import unittest

from agent_reliability_lab.workbench import make_server


class WorkbenchApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.server = make_server(self.temp.name, port=0)
        self.port = self.server.server_port
        self.origin = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        status, _, headers = self.call("GET", "/", include_session=False)
        self.assertEqual(status, 200)
        self.cookie = headers["Set-Cookie"].split(";", 1)[0]
        status, body, _ = self.call("GET", "/api/session")
        self.assertEqual(status, 200)
        self.csrf = body["csrf_token"]

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.temp.cleanup()

    def call(self, method, path, payload=None, *, host=None, origin=None, csrf=None, include_session=True, fetch_site=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        headers = {"Host": host or f"127.0.0.1:{self.port}"}
        if include_session and getattr(self, "cookie", None):
            headers["Cookie"] = self.cookie
        if method == "POST":
            headers["Origin"] = self.origin if origin is None else origin
            if csrf is not False:
                headers["X-ARL-CSRF"] = self.csrf if csrf is None and hasattr(self, "csrf") else (csrf or "")
            headers["Content-Type"] = "application/json"
        elif origin is not None:
            headers["Origin"] = origin
        if fetch_site is not None:
            headers["Sec-Fetch-Site"] = fetch_site
        if payload is None:
            body = None
        elif isinstance(payload, bytes):
            body = payload
            if method == "POST":
                headers["Content-Length"] = str(len(body))
        else:
            body = json.dumps(payload).encode("utf-8")
            if method == "POST":
                headers["Content-Length"] = str(len(body))
        connection.request(method, path, body=body, headers=headers)
        response = connection.getresponse()
        raw = response.read()
        result_headers = dict(response.getheaders())
        status = response.status
        connection.close()
        try:
            decoded = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            decoded = raw
        return status, decoded, result_headers

    def post(self, path, body, **kwargs):
        return self.call("POST", path, body, **kwargs)

    def test_local_ui_and_same_origin_session_headers(self):
        status, body, headers = self.call("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn(b"/assets/app.js", body)
        self.assertIn("default-src 'self'", headers["Content-Security-Policy"])
        self.assertIn("HttpOnly", headers["Set-Cookie"])
        self.assertIn("SameSite=Strict", headers["Set-Cookie"])
        self.assertNotIn("Access-Control-Allow-Origin", headers)

    def test_real_case_state_replay_diff_and_policy_endpoints(self):
        status, baseline, _ = self.post("/api/demo", {"variant": "baseline"})
        self.assertEqual(status, 201)
        status, candidate, _ = self.post("/api/demo", {"variant": "candidate"})
        self.assertEqual(status, 201)
        status, cases, _ = self.call("GET", "/api/cases")
        self.assertEqual(status, 200)
        self.assertEqual(len(cases["cases"]), 2)
        self.assertTrue(all(item["provenance"] == "synthetic" for item in cases["cases"]))
        status, case, _ = self.call("GET", "/api/cases/" + baseline["case_id"])
        self.assertEqual(status, 200)
        requests = [{"boundary": event["boundary"], "operation": event["operation"], "request": event["request"]}
                    for event in case["events"]]
        status, replay, _ = self.post("/api/replay", {"case_id": baseline["case_id"], "requests": requests})
        self.assertEqual(status, 200)
        self.assertFalse(replay["network_used"])
        self.assertEqual(replay["responses"][1]["status"], "shipped")
        status, diff, _ = self.post("/api/diff", {"baseline_id": baseline["case_id"], "candidate_id": candidate["case_id"]})
        self.assertEqual(status, 200)
        self.assertFalse(diff["equal"])
        self.assertEqual(diff["first_divergence"], 1)
        policy = {
            "policy_version": "arl-policy/0.1",
            "allowed_tools": ["lookup_order"],
            "tool_schemas": {"lookup_order": {"type": "object", "properties": {
                "order_id": {"type": "string"}}, "required": ["order_id"], "additionalProperties": False}},
            "max_tool_calls": 1,
        }
        status, report, _ = self.post("/api/policy", {"case_id": baseline["case_id"], "policy": policy})
        self.assertEqual(status, 200)
        self.assertEqual(report["status"], "PASS")
        self.assertIn("observed_interactions_only", report["scope"])

    def test_case_data_gets_require_session_and_same_origin(self):
        status, baseline, _ = self.post("/api/demo", {"variant": "baseline"})
        self.assertEqual(status, 201)
        detail_path = "/api/cases/" + baseline["case_id"]
        status, _, _ = self.call("GET", "/api/cases", include_session=False)
        self.assertEqual(status, 403)
        status, _, _ = self.call("GET", detail_path, include_session=False)
        self.assertEqual(status, 403)
        status, _, _ = self.call("GET", "/api/cases", origin="http://evil.example")
        self.assertEqual(status, 403)
        status, _, _ = self.call("GET", detail_path, fetch_site="cross-site")
        self.assertEqual(status, 403)
        status, listing, _ = self.call("GET", "/api/cases")
        self.assertEqual(status, 200)
        self.assertEqual(len(listing["cases"]), 1)
        status, detail, _ = self.call("GET", detail_path)
        self.assertEqual(status, 200)
        self.assertEqual(detail["case_id"], baseline["case_id"])

    def test_rejects_cross_origin_missing_auth_bad_host_and_preflight(self):
        status, _, _ = self.call("GET", "/api/session", host="evil.example")
        self.assertEqual(status, 421)
        status, _, _ = self.post("/api/demo", {"variant": "baseline"}, host="evil.example")
        self.assertEqual(status, 421)
        status, _, _ = self.post("/api/demo", {"variant": "baseline"}, origin="http://evil.example")
        self.assertEqual(status, 403)
        status, _, _ = self.post("/api/demo", {"variant": "baseline"}, csrf=False)
        self.assertEqual(status, 403)
        status, _, _ = self.post("/api/demo", {"variant": "baseline"}, include_session=False)
        self.assertEqual(status, 403)
        status, _, _ = self.call("OPTIONS", "/api/demo")
        self.assertEqual(status, 403)

    def test_bounded_worker_budget_returns_service_unavailable(self):
        previous_slots = self.server._worker_slots
        class FullWorkerGate:
            def acquire(self, blocking=False):
                return False
        try:
            self.server._worker_slots = FullWorkerGate()
            status, _, _ = self.call("GET", "/api/cases")
            self.assertEqual(status, 503)
        finally:
            self.server._worker_slots = previous_slots

    def test_bad_json_duplicate_keys_and_oversized_body_have_stable_errors(self):
        status, result, _ = self.call("POST", "/api/demo", b'{"variant":"baseline","variant":"candidate"}')
        self.assertEqual(status, 400)
        self.assertIn("error", result)
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        connection.request("POST", "/api/demo", headers={
            "Host": f"127.0.0.1:{self.port}", "Cookie": self.cookie, "Origin": self.origin,
            "X-ARL-CSRF": self.csrf, "Content-Type": "application/json",
            "Content-Length": str(1_048_576 + 1),
        })
        response = connection.getresponse()
        result = json.loads(response.read())
        self.assertEqual(response.status, 413)
        self.assertEqual(result["error"], "Request exceeds the 1 MiB limit")
        connection.close()

    def test_invalid_import_and_arbitrary_paths_are_rejected_without_partial_write(self):
        status, result, _ = self.post("/api/import", {"case": {"case_id": "../../escape"}})
        self.assertEqual(status, 400)
        self.assertIn("error", result)
        status, _, _ = self.call("GET", "/api/cases/../../escape")
        self.assertIn(status, (400, 404))
        self.assertEqual(list(__import__("pathlib").Path(self.temp.name).glob("*.json")), [])


if __name__ == "__main__":
    unittest.main()
