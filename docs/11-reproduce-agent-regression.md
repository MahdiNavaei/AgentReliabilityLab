# Find an AI agent regression without rerunning its tools

A change to a model response, tool argument or tool output can alter a recorded agent interaction. Re-running the original tools during debugging can be undesirable, especially if a tool has side effects. This recipe demonstrates a narrower, deterministic alternative: compare two saved records, replay stored responses only, then evaluate an observed tool contract.

> This is a runnable **synthetic fixture** example for Karnamag v0.1.0-preview, not an actual live agent run or a real-world benchmark. Recorded evidence cannot establish whole-run completeness.

[Watch the 70-second actual workbench walkthrough](https://github.com/MahdiNavaei/Karnamag/releases/download/v0.1.0-preview/Karnamag-v0.1.0-interactive-walkthrough.mp4).

## 1. Install the released preview

Python 3.11+ is required. Download the wheel and its SHA-256 manifest from [the release](https://github.com/MahdiNavaei/Karnamag/releases/tag/v0.1.0-preview), verify its hash, and install it in a fresh virtual environment. The wheel retains the original package name for compatibility.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install --no-index ./agent_reliability_lab-0.1.0-py3-none-any.whl
arl --help
```

On Windows PowerShell, activate with `.venv\Scripts\Activate.ps1`. No provider account, network access during execution, or API key is required for this fixture. Use a fresh directory, since report and case creation refuses overwriting existing files.

## 2. Make a baseline and candidate

Save the following as `generate_fixtures.py` and run `python generate_fixtures.py`. The two JSON fixtures represent the same request sequence, but the candidate has a changed recorded tool response. A third fixture contains a deliberately invalid argument type.

```python
import json
from pathlib import Path

baseline = [
    {
        "boundary": "model",
        "operation": "chat.completions",
        "request": {"messages": [{"role": "user", "content": "Find a synthetic order"}]},
        "response": {"tool": "lookup_order", "arguments": {"order_id": "DEMO-104"}},
    },
    {
        "boundary": "tool",
        "operation": "lookup_order",
        "request": {"order_id": "DEMO-104"},
        "response": {"status": "shipped", "source": "synthetic fixture"},
    },
]
candidate = json.loads(json.dumps(baseline))
candidate[1]["response"]["status"] = "pending"
invalid = json.loads(json.dumps(candidate))
invalid[1]["request"]["order_id"] = 104

for name, events in [("baseline", baseline), ("candidate", candidate), ("invalid", invalid)]:
    Path(f"{name}-input.json").write_text(json.dumps(events, indent=2))

requests = [{key: event[key] for key in ("boundary", "operation", "request")} for event in baseline]
Path("requests.json").write_text(json.dumps(requests, indent=2))
```

```bash
python generate_fixtures.py
arl capture baseline-input.json baseline.json --provenance synthetic --source reproducible-recipe
arl capture candidate-input.json candidate.json --provenance synthetic --source reproducible-recipe
arl capture invalid-input.json invalid.json --provenance synthetic --source reproducible-recipe
```

The capture adapter normalizes user-supplied fixtures. It does not claim that a real SDK or service produced the values.

## 3. Replay the baseline without real tool execution

```bash
arl replay baseline.json --requests requests.json
```

Observed results from the released wheel (shortened):

```json
{
  "responses": [
    {"arguments": {"order_id": "DEMO-104"}, "tool": "lookup_order"},
    {"source": "synthetic fixture", "status": "shipped"}
  ],
  "network_used": false,
  "mode": "recorded-response-only"
}
```

Try the same requests against the invalid fixture. The command rejects the changed request at sequence 1 and exits 2:

```bash
arl replay invalid.json --requests requests.json
```

No tool function is invoked and no network call is made by this recorded-only replay operation.

## 4. Detect the changed response

```bash
arl diff baseline.json candidate.json > diff-result.json
cat diff-result.json
```

Observed output:

```json
{
  "equal": false,
  "first_divergence": 1,
  "differences": [{"seq": 1, "change": "changed"}]
}
```

Sequence indexes are zero-based in the CLI; sequence 1 is step 2 in the workbench. The diff command reports differences but exits 0 on a successful comparison, even when unequal. To turn this into a strict CI gate, inspect the result:

```bash
python -c 'import json,sys; sys.exit(0 if json.load(open("diff-result.json"))["equal"] else 1)'
```

The gate intentionally fails for this changed fixture. A comparison says that the recorded interactions differ, not that every difference is an undesirable regression.

## 5. Check an observed tool policy

Save the following as `policy.json`:

```json
{
  "policy_version": "arl-policy/0.1",
  "allowed_tools": ["lookup_order"],
  "tool_schemas": {
    "lookup_order": {
      "type": "object",
      "properties": {"order_id": {"type": "string"}},
      "required": ["order_id"],
      "additionalProperties": false
    }
  },
  "max_tool_calls": 1,
  "require_approval": false
}
```

```bash
arl policy candidate.json --policy policy.json --output pass.json
arl policy invalid.json --policy policy.json --output fail.json
```

The first report has `status: PASS` and exits 0; the second has `status: FAIL` and exits 1 because the observed `order_id` is numeric, not a string. The candidate passes the policy despite differing from the baseline: comparison and policy checking answer different questions.

## Reproduced results and limitations

Verified on Python 3.12.16 using the published preview wheel with SHA-256 `4c8ad3aa4f4ac62c6082f7cb495881c22024029c4dcc020bd69761081acd384e`. All three fixtures captured; replay returned stored responses with `network_used: false`; request mismatch exited 2; comparison identified sequence 1; valid policy exited 0 and invalid policy exited 1. These are deterministic synthetic checks, not performance or quality scores for real agents.

Karnamag v0.1 does not perform live model inference, rerun an agent, attest completeness, sanitize arbitrary private data, or provide an OS sandbox. The result is evidence about the records provided. Do not treat it as proof of all real-world side effects.

For more detail, see the [README](../README.md), [trace and replay contract](04-trace-replay-contract.md), and [security and privacy](05-security-privacy.md). Issues containing a synthetic reproducible fixture and a clear expected result are especially helpful.

*This technical recipe was prepared with AI assistance and checked against the actual released CLI.*
