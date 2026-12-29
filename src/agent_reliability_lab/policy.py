"""Deterministic policy checks over the evidence available in arl-case/0.1."""
from __future__ import annotations

import json
import math
import re
import xml.etree.ElementTree as ET
from typing import Any

from .core import CaseError, fingerprint, read_bounded_json, validate_case

POLICY_VERSION = "arl-policy/0.1"
POLICY_FIELDS = {"policy_version", "allowed_tools", "tool_schemas", "max_tool_calls",
                 "require_approval", "max_retries", "max_tokens", "max_cost_usd"}
LABEL = re.compile(r"^[A-Za-z0-9_.:/-]{1,128}$")


def load_policy(path: str) -> dict[str, Any]:
    value = read_bounded_json(path)
    validate_policy(value)
    return value


def validate_policy(policy: Any) -> None:
    if not isinstance(policy, dict) or set(policy) - POLICY_FIELDS:
        raise CaseError("policy has unsupported fields")
    if not {"policy_version", "allowed_tools"} <= set(policy) or policy["policy_version"] != POLICY_VERSION:
        raise CaseError("unsupported or incomplete policy version")
    tools = policy["allowed_tools"]
    if (not isinstance(tools, list) or len(tools) > 500
            or any(not isinstance(name, str) or not LABEL.fullmatch(name) for name in tools)
            or len(tools) != len(set(tools))):
        raise CaseError("allowed_tools must be unique bounded identifiers")
    schemas = policy.get("tool_schemas", {})
    if not isinstance(schemas, dict) or not set(schemas) <= set(tools):
        raise CaseError("tool_schemas must describe only allow-listed tools")
    for name, schema in schemas.items():
        _validate_tool_schema(name, schema)
    if "max_tool_calls" in policy and (type(policy["max_tool_calls"]) is not int or policy["max_tool_calls"] < 0):
        raise CaseError("max_tool_calls must be a non-negative integer")
    if "require_approval" in policy and type(policy["require_approval"]) is not bool:
        raise CaseError("require_approval must be boolean")
    for unsupported in ("max_retries", "max_tokens", "max_cost_usd"):
        if unsupported in policy:
            value = policy[unsupported]
            if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
                raise CaseError(f"{unsupported} must be a finite non-negative number")


def _validate_tool_schema(name: str, schema: Any) -> None:
    if not isinstance(schema, dict) or set(schema) - {"type", "properties", "required", "additionalProperties"}:
        raise CaseError(f"unsupported schema fields for tool {name}")
    if schema.get("type") != "object":
        raise CaseError(f"tool schema for {name} must have type object")
    properties = schema.get("properties", {})
    required = schema.get("required", [])
    if (not isinstance(properties, dict) or not isinstance(required, list)
            or any(not isinstance(key, str) or key not in properties for key in required)):
        raise CaseError(f"invalid properties or required list for tool {name}")
    if type(schema.get("additionalProperties", False)) is not bool:
        raise CaseError(f"additionalProperties must be boolean for tool {name}")
    allowed_types = {"string", "integer", "number", "boolean", "array", "object", "null"}
    for key, spec in properties.items():
        if (not isinstance(key, str) or not isinstance(spec, dict)
                or set(spec) != {"type"} or not isinstance(spec["type"], str)
                or spec["type"] not in allowed_types):
            raise CaseError(f"unsupported property schema for tool {name}")


def _matches_type(value: Any, expected: str) -> bool:
    if expected == "null":
        return value is None
    if expected == "boolean":
        return type(value) is bool
    if expected == "integer":
        return type(value) is int
    if expected == "number":
        return type(value) in (int, float) and math.isfinite(value)
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    return isinstance(value, str)


def _check_arguments(arguments: Any, schema: dict[str, Any]) -> list[str]:
    problems: list[str] = []
    if not isinstance(arguments, dict):
        return ["tool arguments must be a JSON object"]
    properties = schema.get("properties", {})
    for key in schema.get("required", []):
        if key not in arguments:
            problems.append(f"required argument {key!r} is missing")
    for key, value in arguments.items():
        if key not in properties:
            if schema.get("additionalProperties", False) is False:
                problems.append(f"argument {key!r} is not declared")
        elif not _matches_type(value, properties[key]["type"]):
            problems.append(f"argument {key!r} has the wrong JSON type")
    return problems


def evaluate(case: dict[str, Any], policy: dict[str, Any]) -> dict[str, Any]:
    validate_case(case)
    validate_policy(policy)
    checks: list[dict[str, str]] = []
    tool_events = [event for event in case["events"] if event["boundary"] == "tool"]
    allowed = set(policy["allowed_tools"])
    for event in tool_events:
        operation = event["operation"]
        if operation not in allowed:
            checks.append({"id": f"tool-allowlist-{event['seq']}", "status": "fail",
                           "message": f"tool operation {operation!r} is not allow-listed"})
            continue
        schema = policy.get("tool_schemas", {}).get(operation)
        if schema is not None:
            problems = _check_arguments(event["request"], schema)
            checks.append({"id": f"tool-schema-{event['seq']}", "status": "fail" if problems else "pass",
                           "message": "; ".join(problems) if problems else f"arguments for {operation!r} match the declared schema"})
    if "max_tool_calls" in policy:
        actual, limit = len(tool_events), policy["max_tool_calls"]
        checks.append({"id": "tool-call-budget", "status": "fail" if actual > limit else "pass",
                       "message": f"observed {actual} tool calls; configured maximum is {limit}"})
    if policy.get("require_approval", False) and tool_events:
        checks.append({"id": "approval-order", "status": "insufficient_evidence",
                       "message": "approval events and their ordering are not represented in arl-case/0.1"})
    for key, label in (("max_retries", "retry budget"), ("max_tokens", "token budget"), ("max_cost_usd", "cost budget")):
        if key in policy:
            checks.append({"id": label.replace(" ", "-"), "status": "insufficient_evidence",
                           "message": f"{label} cannot be evaluated because arl-case/0.1 lacks the required evidence"})
    if any(check["status"] == "fail" for check in checks):
        status = "FAIL"
    elif any(check["status"] == "insufficient_evidence" for check in checks):
        status = "INSUFFICIENT_EVIDENCE"
    else:
        status = "PASS"
    return {
        "report_version": "arl-policy-report/0.1",
        "status": status,
        "scope": "observed_interactions_only; case completeness is not represented by arl-case/0.1",
        "case_id": case["case_id"],
        "case_sha256": fingerprint(case),
        "policy_sha256": fingerprint(policy),
        "evidence": {"provenance": case["provenance"]["kind"], "events": len(case["events"]),
                     "tool_calls_observed": len(tool_events)},
        "checks": checks,
    }


def render_report(report: dict[str, Any], fmt: str) -> str:
    if fmt == "json":
        return json.dumps(report, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
    if fmt == "markdown":
        lines = [
            "# AgentReliabilityLab policy report", "",
            f"- **Status:** {report['status']}",
            f"- **Scope:** {report['scope']}",
            f"- **Case:** {report['case_id']}",
            f"- **Case SHA-256:** `{report['case_sha256']}`",
            f"- **Policy SHA-256:** `{report['policy_sha256']}`",
            f"- **Evidence:** {report['evidence']['provenance']} · {report['evidence']['events']} events · {report['evidence']['tool_calls_observed']} tool calls",
            "", "| Check | Status | Result |", "|---|---|---|",
        ]
        lines.extend("| " + item["id"] + " | " + item["status"] + " | " +
                     item["message"].replace("|", "&#124;") + " |" for item in report["checks"])
        return "\n".join(lines) + "\n"
    if fmt == "junit":
        failures = sum(item["status"] == "fail" for item in report["checks"])
        skipped = sum(item["status"] == "insufficient_evidence" for item in report["checks"])
        suite = ET.Element("testsuite", {
            "name": "arl-policy", "tests": str(len(report["checks"])),
            "failures": str(failures), "skipped": str(skipped),
        })
        for item in report["checks"]:
            case = ET.SubElement(suite, "testcase", {"classname": "arl.policy", "name": item["id"]})
            if item["status"] == "fail":
                ET.SubElement(case, "failure", {"message": item["message"]})
            elif item["status"] == "insufficient_evidence":
                ET.SubElement(case, "skipped", {"message": item["message"]})
        ET.indent(suite)
        return ET.tostring(suite, encoding="unicode") + "\n"
    raise CaseError("unsupported report format")
