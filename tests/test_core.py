import json
import socket
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from agent_reliability_lab.core import CaseError, ReplayError, diff_cases, loads_case, make_case, read_case, replay, write_case


def fixture_case(response="ok"):
    return make_case([{"boundary": "tool", "operation": "lookup", "request": {"id": 7, "token": "private"}, "response": {"result": response}}], source="unit test", provenance="recorded_mock")


class FoundationTests(unittest.TestCase):
    def test_roundtrip_redacts_secret_and_replays_without_execution(self):
        case = fixture_case()
        self.assertEqual(case["events"][0]["request"]["token"], "[REDACTED]")
        request = [{"boundary": "tool", "operation": "lookup", "request": {"id": 7, "token": "caller-secret"}}]
        with patch.object(socket, "create_connection", side_effect=AssertionError("network tripwire")) as tripwire:
            self.assertEqual(replay(case, request), [{"result": "ok"}])
            tripwire.assert_not_called()

    def test_divergence_and_exhaustion_fail_closed(self):
        case = fixture_case()
        with self.assertRaisesRegex(ReplayError, "divergence"):
            replay(case, [{"boundary": "tool", "operation": "delete", "request": {"id": 7}}])
        with self.assertRaisesRegex(ReplayError, "count mismatch"):
            replay(case, [])

    def test_tampering_and_unknown_event_rejected(self):
        case = fixture_case()
        changed = json.loads(json.dumps(case))
        changed["events"][0]["response"]["result"] = "tampered"
        with self.assertRaisesRegex(CaseError, "digest mismatch|integrity"):
            loads_case(json.dumps(changed))
        unknown = json.loads(json.dumps(case))
        unknown["events"][0]["kind"] = "custom"
        with self.assertRaisesRegex(CaseError, "fields|unsupported"):
            loads_case(json.dumps(unknown))

    def test_bad_order_duplicates_schema_and_path_traversal_rejected(self):
        case = fixture_case()
        bad = json.loads(json.dumps(case))
        bad["events"][0]["seq"] = 2
        with self.assertRaisesRegex(CaseError, "ordering"):
            loads_case(json.dumps(bad))
        with self.assertRaisesRegex(CaseError, "duplicate JSON key"):
            loads_case('{"schema_version":"x","schema_version":"y"}')
        bad = json.loads(json.dumps(case))
        bad["unexpected"] = True
        with self.assertRaisesRegex(CaseError, "fields"):
            loads_case(json.dumps(bad))
        bad = json.loads(json.dumps(case))
        bad["case_id"] = "../../outside"
        with self.assertRaisesRegex(CaseError, "UUID"):
            loads_case(json.dumps(bad))

    def test_import_uses_case_id_basename_and_refuses_overwrite(self):
        case = fixture_case()
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "case.json"
            write_case(src, case)
            got = read_case(src)
            self.assertEqual(got["case_id"], case["case_id"])
            with self.assertRaises(CaseError):
                write_case(src, case)

    def test_diff_is_deterministic(self):
        left = fixture_case("ok")
        right = fixture_case("changed")
        result = diff_cases(left, right)
        self.assertEqual(result["first_divergence"], 0)
        self.assertEqual(result, diff_cases(left, right))


if __name__ == "__main__":
    unittest.main()
