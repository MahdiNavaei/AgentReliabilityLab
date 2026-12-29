# Lost acknowledgement fault-injection experiment

Executable evidence for Karnamag's registered-tool capture and recorded-only replay. This is a controlled local experiment, not a customer's incident, production benchmark, or live LLM run. A scripted controller invokes a real Python function that commits a synthetic ticket to a local SQLite database. A deterministic fault raises an exception after commit. No external API or credentials are required.

## Reproduce

Download the `agent_reliability_lab-0.1.0-py3-none-any.whl` from the [v0.1.0-preview release](https://github.com/MahdiNavaei/Karnamag/releases/tag/v0.1.0-preview) and verify SHA-256 `4c8ad3aa4f4ac62c6082f7cb495881c22024029c4dcc020bd69761081acd384e`. Use Python 3.11+ and a fresh virtual environment. Tested with Python 3.12.16 and SQLite 3.55.0.

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install --no-index ./agent_reliability_lab-0.1.0-py3-none-any.whl
python experiment.py --out run-local
```

On Windows PowerShell, activate with `.venv\Scripts\Activate.ps1`. The output directory must not already exist. The script creates three independent databases, captured cases, CLI policy reports, replay/mismatch evidence, and `results.json`. The included [`results.json`](results.json) is byte-identical across three fresh runs of this experiment; UUID/timestamp-bearing cases may differ. The 100 Python API replay operations per run were monitored with a Python socket audit hook; the additional successful CLI replay reported `network_used: false`. All replays left the ticket database bytes unchanged. The fixed destination uses a unique logical action ID, not a claim that Karnamag enforces idempotency.

No network-wide packet capture or production concurrency was tested. The observed one-call budget intentionally fails **both** two-call retries, including the idempotent retry; this is a strict call-count gate, not a semantic duplicate-effect detector. The recorded trace does not prove completeness or reveal the destination database state on its own. Inspect the database facts separately before drawing conclusions. All test inputs are synthetic and AI assisted in experiment preparation; claims are based on the executed released wheel.
