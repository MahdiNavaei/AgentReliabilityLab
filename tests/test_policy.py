"""Tests for deterministic tool-contract policy evaluation."""
import unittest

from agent_reliability_lab.core import make_case
from agent_reliability_lab.policy import evaluate, render_report, validate_policy


BASE_POLICY = {
    "policy_version": "arl-policy/0.1",
    "allowed_tools": ["lookup_order"],
    "tool_schemas": {
        "lookup_order": {
            "type": "object",
            "properties": {"order_id": {"type": "string"}},
            "required": ["order_id"],
            "additionalProperties": False,
        }
    },
    "max_tool_calls": 1,
}


def case_for(operation="lookup_order", request=None):
    if request is None:
        request = {"order_id": "SYNTH-01"}
    return make_case([{"boundary": "tool", "operation": operation, "request": request,
                       "response": {"status": "recorded"}}],
                     source="policy-test", provenance="synthetic")


class PolicyTests(unittest.TestCase):
    def test_passes_allowlist_schema_and_observed_tool_budget(self):
        report = evaluate(case_for(), BASE_POLICY)
        self.assertEqual(report["status"], "PASS")
        self.assertEqual([item["status"] for item in report["checks"]], ["pass", "pass"])
        self.assertEqual(len(report["case_sha256"]), 64)

    def test_disallowed_operation_fails(self):
        report = evaluate(case_for("delete_record"), BASE_POLICY)
        self.assertEqual(report["status"], "FAIL")
        self.assertIn("not allow-listed", report["checks"][0]["message"])

    def test_missing_schema_evidence_is_insufficient_not_pass(self):
        policy = {**BASE_POLICY, "require_approval": True, "max_retries": 0, "max_cost_usd": 0.5}
        report = evaluate(case_for(), policy)
        self.assertEqual(report["status"], "INSUFFICIENT_EVIDENCE")
        self.assertEqual([item["status"] for item in report["checks"][-3:]],
                         ["insufficient_evidence"] * 3)
        self.assertIn("approval", render_report(report, "markdown"))
        self.assertIn('skipped="3"', render_report(report, "junit"))

    def test_contract_rejects_unsupported_schema_and_unknown_keys(self):
        with self.assertRaisesRegex(ValueError, "unsupported schema fields"):
            validate_policy({**BASE_POLICY, "tool_schemas": {"lookup_order": {
                "type": "object", "properties": {}, "format": "mystery"}}})
        with self.assertRaisesRegex(ValueError, "unsupported fields"):
            validate_policy({**BASE_POLICY, "allow_all": True})


if __name__ == "__main__":
    unittest.main()
