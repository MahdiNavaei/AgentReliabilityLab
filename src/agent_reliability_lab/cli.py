"""Command-line entry point for the local JSON foundation."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
import argparse

from .adapters.http_capture import CaptureSession
from .benchmark import run_dataset

from .core import CaseError, diff_cases, import_case, make_case, read_bounded_json, read_case, replay, write_case
from .policy import evaluate, load_policy, render_report
from .workbench import serve


def _write_report(path: str, data: str) -> None:
    try:
        with Path(path).open("x", encoding="utf-8", newline="\n") as handle:
            handle.write(data)
    except OSError as exc:
        raise CaseError("cannot safely write report; output must be a new file") from exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="arl", description="Karnamag: validate and replay local recorded agent interactions.")
    sub = parser.add_subparsers(dest="command", required=True)
    capture = sub.add_parser("capture", help="normalize a recorded/mock interaction JSON file")
    capture.add_argument("input")
    capture.add_argument("output")
    capture.add_argument("--source", default="local-json-fixture")
    capture.add_argument("--provenance", choices=("synthetic", "recorded_mock"), default="recorded_mock")
    demo = sub.add_parser("demo", help="write a clearly synthetic two-step demo case")
    demo.add_argument("--output", default="demo-case.json")
    imp = sub.add_parser("import", help="validate and safely import one case into a local store")
    imp.add_argument("case")
    imp.add_argument("--store", required=True)
    val = sub.add_parser("validate", help="strictly validate one case")
    val.add_argument("case")
    rep = sub.add_parser("replay", help="return recorded responses for matching JSON requests; never calls tools")
    rep.add_argument("case")
    rep.add_argument("--requests", required=True, help="bounded JSON array with boundary, operation, and request fields")
    df = sub.add_parser("diff", help="deterministically compare two cases")
    df.add_argument("baseline")
    df.add_argument("candidate")
    pol = sub.add_parser("policy", help="evaluate deterministic tool contracts and emit a CI report")
    pol.add_argument("case")
    pol.add_argument("--policy", required=True)
    pol.add_argument("--format", choices=("json", "junit", "markdown"), default="json")
    pol.add_argument("--output", help="write report to a new file; refuses overwrite")
    http_capture = sub.add_parser("capture-openai-http", help="explicitly capture one loopback OpenAI-compatible chat completion")
    http_capture.add_argument("--endpoint", required=True, help="literal-loopback HTTP /v1/chat/completions URL")
    http_capture.add_argument("--request", required=True, help="bounded JSON chat completion request object")
    http_capture.add_argument("--output", required=True, help="new case file path")
    http_capture.add_argument("--api-key-env", default="ARL_API_KEY", help="environment variable holding an optional local-server key")
    http_capture.add_argument("--timeout", type=float, default=5.0, help="HTTP timeout in seconds (maximum 30)")
    http_capture.add_argument("--observation", choices=("deterministic_mock", "caller_declared_local_inference"), default="deterministic_mock", help="caller-declared source label; not provider attestation")
    benchmark = sub.add_parser("benchmark", help="run the versioned synthetic diff-contract benchmark")
    benchmark.add_argument("--dataset", required=True, help="versioned synthetic dataset JSON")
    benchmark.add_argument("--output", help="write report to a new JSON file; refuses overwrite")
    work = sub.add_parser("workbench", help="run the local-only browser workbench")
    work.add_argument("--store", default="./arl-cases", help="directory for validated local case JSON")
    work.add_argument("--port", type=int, default=8765)
    args = parser.parse_args(argv)
    try:
        if args.command == "capture":
            interactions = read_bounded_json(args.input)
            if not isinstance(interactions, list):
                raise CaseError("capture input must be a JSON array")
            case = make_case(interactions, source=args.source, provenance=args.provenance)
            write_case(args.output, case)
            print(f"captured {len(case['events'])} recorded interactions")
        elif args.command == "demo":
            interactions = [
                {"boundary": "model", "operation": "chat.completions", "request": {"messages": [{"role": "user", "content": "Find a synthetic order"}]}, "response": {"tool": "lookup_order", "arguments": {"order_id": "DEMO-104"}}},
                {"boundary": "tool", "operation": "lookup_order", "request": {"order_id": "DEMO-104"}, "response": {"status": "shipped", "source": "synthetic fixture"}},
            ]
            case = make_case(interactions, source="builtin-demo", provenance="synthetic")
            write_case(args.output, case)
            print("wrote synthetic demo")
        elif args.command == "import":
            import_case(args.case, args.store)
            print("imported validated case")
        elif args.command == "validate":
            case = read_case(args.case)
            print(f"VALID {case['case_id']} events={len(case['events'])} provenance={case['provenance']['kind']}")
        elif args.command == "replay":
            case = read_case(args.case)
            requests = read_bounded_json(args.requests)
            if not isinstance(requests, list):
                raise CaseError("replay requests must be a JSON array")
            print(json.dumps(replay(case, requests), indent=2, ensure_ascii=False))
        elif args.command == "diff":
            print(json.dumps(diff_cases(read_case(args.baseline), read_case(args.candidate)), indent=2))
        elif args.command == "capture-openai-http":
            request = read_bounded_json(args.request)
            if not isinstance(request, dict):
                raise CaseError("chat completion request must be an object")
            api_key = os.environ.get(args.api_key_env)
            capture = CaptureSession(observation=args.observation)
            result = capture.chat_completion(args.endpoint, request, api_key=api_key, timeout=args.timeout)
            write_case(args.output, capture.to_case())
            if result.error_kind is not None:
                print(f"captured local transport failure kind={result.error_kind}")
            else:
                print(f"captured local OpenAI-compatible response status={result.status}")
        elif args.command == "benchmark":
            dataset = read_bounded_json(args.dataset)
            report = run_dataset(dataset)
            rendered = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
            if args.output:
                _write_report(args.output, rendered)
            else:
                print(rendered, end="")
            return 0 if report["status"] == "PASS" else 1
        elif args.command == "workbench":
            serve(args.store, args.port)
        elif args.command == "policy":
            report = evaluate(read_case(args.case), load_policy(args.policy))
            rendered = render_report(report, args.format)
            if args.output:
                _write_report(args.output, rendered)
            else:
                print(rendered, end="")
            return {"PASS": 0, "FAIL": 1, "INSUFFICIENT_EVIDENCE": 3}[report["status"]]
    except CaseError as exc:
        print(f"arl: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
