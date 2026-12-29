"""Versioned synthetic diff-contract benchmark tests."""
from pathlib import Path
import unittest

from agent_reliability_lab.benchmark import run_dataset
from agent_reliability_lab.core import CaseError, read_bounded_json


class BenchmarkTests(unittest.TestCase):
    def test_versioned_synthetic_dataset_reports_measured_contract_outcomes(self):
        path = Path(__file__).resolve().parents[1] / "examples" / "benchmark-0.1.json"
        report = run_dataset(read_bounded_json(path))
        self.assertEqual(report["status"], "PASS")
        self.assertEqual(report["scope"], "synthetic_contract_conformance_only")
        self.assertEqual(report["scenario_count"], 3)
        self.assertEqual(report["assertions_passed"], report["assertions_total"])
        self.assertEqual(report["network_calls"], 0)
        self.assertEqual(report["live_model_calls"], 0)
        self.assertGreaterEqual(report["elapsed_ms"], 0)
        self.assertEqual(report["scenarios"][1]["observed_first_divergence"], 1)

    def test_unknown_schema_and_conflicting_expectations_are_rejected(self):
        with self.assertRaisesRegex(CaseError, "unsupported benchmark"):
            run_dataset({"dataset_version": "arl-benchmark/9", "dataset_id": "x", "scenarios": []})
        dataset = {
            "dataset_version": "arl-benchmark/0.1", "dataset_id": "small",
            "scenarios": [{
                "id": "contradictory", "baseline": [], "candidate": [],
                "expected_equal": False, "expected_first_divergence": None,
            }],
        }
        with self.assertRaisesRegex(CaseError, "conflicts with equality"):
            run_dataset(dataset)


if __name__ == "__main__":
    unittest.main()
