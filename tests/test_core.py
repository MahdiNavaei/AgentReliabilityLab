import json
import os
import socket
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from agent_reliability_lab.core import (
    CaseError, ReplayError, canonical, diff_cases, fingerprint, import_case, loads_case,
    loads_json, make_case, read_case, replay, write_case,
)


def fixture_case(response="ok", request=None):
    if request is None:
        request = {"id": 7, "token": "private"}
    return make_case([{"boundary": "tool", "operation": "lookup", "request": request, "response": {"result": response}}],
                     source="unit-test", provenance="recorded_mock")


def reseal(case):
    case["integrity"]["digest"] = fingerprint({key: value for key, value in case.items() if key != "integrity"})
    return case


class FoundationTests(unittest.TestCase):
    def test_roundtrip_redacts_and_replay_discloses_normalized_match(self):
        case = fixture_case()
        self.assertEqual(case["events"][0]["request"]["token"], "[REDACTED]")
        request = [{"boundary": "tool", "operation": "lookup", "request": {"id": 7, "token": "caller-secret"}}]
        with patch.object(socket, "create_connection", side_effect=AssertionError("network tripwire")) as tripwire:
            result = replay(case, request)
            tripwire.assert_not_called()
        self.assertEqual(result["responses"], [{"result": "ok"}])
        self.assertFalse(result["network_used"])
        self.assertIn("not compared", result["match_semantics"])
        self.assertEqual(result["normalized_fields"], ["/events/0/request/token"])

    def test_replay_requires_exact_envelope_even_for_null_recorded_request(self):
        case = make_case([{"boundary": "tool", "operation": "lookup", "request": None, "response": {"result": "ok"}}], source="unit-test", provenance="recorded_mock")
        with self.assertRaisesRegex(ReplayError, "exactly boundary"):
            replay(case, [{"boundary": "tool", "operation": "lookup"}])
        result = replay(case, [{"boundary": "tool", "operation": "lookup", "request": None}])
        self.assertEqual(result["responses"], [{"result": "ok"}])

    def test_divergence_and_exhaustion_fail_closed(self):
        case = fixture_case()
        with self.assertRaisesRegex(ReplayError, "divergence"):
            replay(case, [{"boundary": "tool", "operation": "delete", "request": {"id": 7}}])
        with self.assertRaisesRegex(ReplayError, "count mismatch"):
            replay(case, [])

    def test_tampered_and_self_resealed_unredacted_case_rejected_without_secret_echo(self):
        case = fixture_case()
        changed = json.loads(json.dumps(case))
        changed["events"][0]["response"]["result"] = "tampered"
        with self.assertRaisesRegex(CaseError, "digest mismatch|integrity"):
            loads_case(json.dumps(changed))
        forged = json.loads(json.dumps(case))
        forged["events"][0]["request"] = {"password": "SENTINEL_SECRET_VALUE"}
        forged["events"][0]["request_sha256"] = fingerprint(forged["events"][0]["request"])
        reseal(forged)
        with self.assertRaises(CaseError) as raised:
            loads_case(json.dumps(forged))
        self.assertIn("unredacted sensitive", str(raised.exception))
        self.assertNotIn("SENTINEL_SECRET_VALUE", str(raised.exception))

    def test_bad_order_duplicates_schema_and_traversal_rejected(self):
        case = fixture_case()
        bad = json.loads(json.dumps(case))
        bad["events"][0]["seq"] = 2
        with self.assertRaisesRegex(CaseError, "ordering"):
            loads_case(json.dumps(bad))
        with self.assertRaisesRegex(CaseError, "duplicate JSON"):
            loads_json('{"x":1,"x":2}')
        bad = json.loads(json.dumps(case))
        bad["unexpected"] = True
        with self.assertRaisesRegex(CaseError, "fields"):
            loads_case(json.dumps(bad))
        bad = json.loads(json.dumps(case))
        bad["case_id"] = "../../outside"
        with self.assertRaisesRegex(CaseError, "UUID"):
            loads_case(json.dumps(bad))

    def test_all_scalar_payloads_and_total_case_are_bounded(self):
        with self.assertRaisesRegex(CaseError, "exceeds 128000"):
            fixture_case(request="x" * 130_000)
        with self.assertRaisesRegex(CaseError, "exceeds 1048576"):
            loads_case(b" " * 1_048_577)

    def test_bounded_json_input_depth_and_duplicate_keys(self):
        with self.assertRaisesRegex(CaseError, "exceeds 4 bytes"):
            loads_json('"12345"', max_bytes=4)
        with self.assertRaisesRegex(CaseError, "nesting"):
            loads_json("[" * 22 + "0" + "]" * 22)
        with self.assertRaisesRegex(CaseError, "duplicate JSON"):
            loads_json('{"request":{"id":1,"id":2}}')

    def test_bearer_placeholder_redaction_metadata_roundtrips(self):
        case = make_case([{
            "boundary": "model", "operation": "chat.completions",
            "request": {"messages": [{"role": "user", "content": "Bearer first-secret and Bearer second-secret"}]},
            "response": {"choices": []},
        }], source="unit-test", provenance="recorded_mock")
        self.assertEqual(
            case["events"][0]["request"]["messages"][0]["content"],
            "Bearer [REDACTED] and Bearer [REDACTED]",
        )
        self.assertEqual(case["redaction"]["paths"], ["/events/0/request/messages/0/content"])
        self.assertNotIn("first-secret", json.dumps(case))
        self.assertNotIn("second-secret", json.dumps(case))

    def test_json_pointer_escaping_and_no_secret_values_in_paths(self):
        case = fixture_case(request={"a/b~c": {"password": "NEVER_IN_POINTER"}})
        paths = case["redaction"]["paths"]
        self.assertEqual(paths, ["/events/0/request/a~1b~0c/password"])
        self.assertNotIn("NEVER_IN_POINTER", json.dumps(paths))
        self.assertEqual(replay(case, [{"boundary": "tool", "operation": "lookup",
                                        "request": {"a/b~c": {"password": "different"}}}])["normalized_fields"],
                         ["/events/0/request/a~1b~0c/password"])

    def test_atomic_write_refuses_overwrite_and_preserves_target_on_replace_failure(self):
        case = fixture_case()
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "case.json"
            write_case(target, case)
            before = target.read_bytes()
            with self.assertRaises(CaseError):
                write_case(target, fixture_case("new"))
            with patch("agent_reliability_lab.core.os.replace", side_effect=OSError("tripwire")):
                with self.assertRaises(CaseError):
                    write_case(target, fixture_case("new"), overwrite=True)
            self.assertEqual(target.read_bytes(), before)
            self.assertEqual(list(Path(tmp).glob(".arl-case-*.tmp")), [])

    def test_import_refuses_symlink_store_and_never_uses_case_path(self):
        case = fixture_case()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "case.json"
            write_case(src, case)
            real_store = root / "real-store"
            real_store.mkdir()
            link_store = root / "linked-store"
            link_store.symlink_to(real_store, target_is_directory=True)
            with self.assertRaisesRegex(CaseError, "symlink"):
                import_case(src, link_store)
            target = import_case(src, root / "safe-store")
            self.assertEqual(target.name, case["case_id"] + ".json")
            self.assertEqual(target.parent, root / "safe-store")

    def test_diff_is_deterministic(self):
        left = fixture_case("ok")
        right = fixture_case("changed")
        result = diff_cases(left, right)
        self.assertEqual(result["first_divergence"], 0)
        self.assertEqual(result, diff_cases(left, right))


if __name__ == "__main__":
    unittest.main()
