"""Command-line entry point for the local JSON foundation."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .core import CaseError, diff_cases, import_case, make_case, read_case, replay, write_case


def _json_file(path: str):
    try:
        value = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CaseError(f"cannot read JSON input {path}: {exc}") from exc
    return value


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="arl", description="Validate and replay local recorded agent interactions.")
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
    rep.add_argument("--requests", required=True, help="JSON array with boundary, operation, and request fields")
    df = sub.add_parser("diff", help="deterministically compare two cases")
    df.add_argument("baseline")
    df.add_argument("candidate")
    args = parser.parse_args(argv)
    try:
        if args.command == "capture":
            interactions = _json_file(args.input)
            if not isinstance(interactions, list):
                raise CaseError("capture input must be a JSON array")
            case = make_case(interactions, source=args.source, provenance=args.provenance)
            write_case(args.output, case)
            print(f"captured {len(case['events'])} recorded interactions to {args.output}")
        elif args.command == "demo":
            interactions = [
                {"boundary": "model", "operation": "chat.completions", "request": {"messages": [{"role": "user", "content": "Find a synthetic order"}]}, "response": {"tool": "lookup_order", "arguments": {"order_id": "DEMO-104"}}},
                {"boundary": "tool", "operation": "lookup_order", "request": {"order_id": "DEMO-104"}, "response": {"status": "shipped", "source": "synthetic fixture"}},
            ]
            case = make_case(interactions, source="built-in two-step example", provenance="synthetic")
            write_case(args.output, case)
            print(f"wrote synthetic demo to {args.output}")
        elif args.command == "import":
            target = import_case(args.case, args.store)
            print(f"imported validated case to {target}")
        elif args.command == "validate":
            case = read_case(args.case)
            print(f"VALID {case['case_id']} events={len(case['events'])} provenance={case['provenance']['kind']}")
        elif args.command == "replay":
            case = read_case(args.case)
            requests = _json_file(args.requests)
            if not isinstance(requests, list):
                raise CaseError("replay requests must be a JSON array")
            print(json.dumps({"mode": "recorded-response-only", "network_used": False, "responses": replay(case, requests)}, indent=2, ensure_ascii=False))
        elif args.command == "diff":
            print(json.dumps(diff_cases(read_case(args.baseline), read_case(args.candidate)), indent=2))
    except CaseError as exc:
        print(f"arl: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
