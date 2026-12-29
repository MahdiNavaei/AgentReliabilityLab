"""Versioned synthetic contract benchmark; no models, providers, or network."""
from __future__ import annotations

import re
import time
from typing import Any

from .core import CaseError, MAX_EVENT_COUNT, diff_cases, make_case

BENCHMARK_VERSION = "arl-benchmark/0.1"
_DATASET_LABEL = re.compile(r"^[A-Za-z0-9_.:/-]{1,128}$")


def run_dataset(dataset: Any) -> dict[str, Any]:
    if not isinstance(dataset, dict) or set(dataset) != {"dataset_version", "dataset_id", "scenarios"}:
        raise CaseError("benchmark dataset must contain exactly dataset_version, dataset_id, and scenarios")
    if dataset["dataset_version"] != BENCHMARK_VERSION:
        raise CaseError("unsupported benchmark dataset version")
    dataset_id = dataset["dataset_id"]
    if not isinstance(dataset_id, str) or not _DATASET_LABEL.fullmatch(dataset_id):
        raise CaseError("benchmark dataset ID must be a safe identifier")
    scenarios = dataset["scenarios"]
    if not isinstance(scenarios, list) or not 1 <= len(scenarios) <= 100:
        raise CaseError("benchmark scenarios must be a non-empty array of at most 100 items")

    started = time.perf_counter_ns()
    results: list[dict[str, Any]] = []
    assertions_total = 0
    assertions_passed = 0
    seen: set[str] = set()
    for index, scenario in enumerate(scenarios):
        if not isinstance(scenario, dict) or set(scenario) != {
            "id", "baseline", "candidate", "expected_equal", "expected_first_divergence"
        }:
            raise CaseError(f"benchmark scenario {index} has unsupported or missing fields")
        scenario_id = scenario["id"]
        if (not isinstance(scenario_id, str) or not _DATASET_LABEL.fullmatch(scenario_id)
                or scenario_id in seen):
            raise CaseError(f"benchmark scenario {index} has an invalid or duplicate ID")
        seen.add(scenario_id)
        baseline = scenario["baseline"]
        candidate = scenario["candidate"]
        if (not isinstance(baseline, list) or not isinstance(candidate, list)
                or len(baseline) > MAX_EVENT_COUNT or len(candidate) > MAX_EVENT_COUNT):
            raise CaseError(f"benchmark scenario {scenario_id} has invalid interaction arrays")
        expected_equal = scenario["expected_equal"]
        expected_first = scenario["expected_first_divergence"]
        if type(expected_equal) is not bool:
            raise CaseError(f"benchmark scenario {scenario_id} expected_equal must be boolean")
        if expected_first is not None and (type(expected_first) is not int or expected_first < 0):
            raise CaseError(f"benchmark scenario {scenario_id} has an invalid divergence index")
        if expected_equal != (expected_first is None):
            raise CaseError(f"benchmark scenario {scenario_id} expected divergence conflicts with equality")

        case_started = time.perf_counter_ns()
        left = make_case(baseline, source="benchmark-0.1", provenance="synthetic")
        right = make_case(candidate, source="benchmark-0.1", provenance="synthetic")
        observed = diff_cases(left, right)
        observed_equal = observed["equal"]
        observed_first = observed["first_divergence"]
        checks = [
            observed_equal == expected_equal,
            observed_first == expected_first,
        ]
        elapsed_ms = (time.perf_counter_ns() - case_started) / 1_000_000
        assertions_passed += sum(checks)
        assertions_total += len(checks)
        results.append({
            "id": scenario_id,
            "expected_equal": expected_equal,
            "observed_equal": observed_equal,
            "expected_first_divergence": expected_first,
            "observed_first_divergence": observed_first,
            "assertions_passed": sum(checks),
            "assertions_total": len(checks),
            "elapsed_ms": round(elapsed_ms, 3),
        })

    elapsed_ms = (time.perf_counter_ns() - started) / 1_000_000
    return {
        "benchmark_version": BENCHMARK_VERSION,
        "dataset_id": dataset_id,
        "dataset_version": dataset["dataset_version"],
        "scope": "synthetic_contract_conformance_only",
        "status": "PASS" if assertions_passed == assertions_total else "FAIL",
        "assertions_passed": assertions_passed,
        "assertions_total": assertions_total,
        "scenario_count": len(results),
        "network_calls": 0,
        "live_model_calls": 0,
        "elapsed_ms": round(elapsed_ms, 3),
        "scenarios": results,
    }
