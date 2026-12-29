#!/usr/bin/env python3
"""Controlled local fault-injection experiment. No external service or LLM."""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import sqlite3
import subprocess
import sys
from agent_reliability_lab import __version__
from agent_reliability_lab.adapters.http_capture import CaptureSession
from agent_reliability_lab.core import write_case, replay, diff_cases, ReplayError

REQ = {"action_id": "case-042", "subject": "Synthetic incident ticket"}
TOOL = "create_ticket"
POLICY = {"policy_version":"arl-policy/0.1", "allowed_tools":[TOOL],
          "tool_schemas":{TOOL:{"type":"object","properties":{"action_id":{"type":"string"},"subject":{"type":"string"}},"required":["action_id","subject"],"additionalProperties":False}},
          "max_tool_calls":1}

def json_out(path, data):
    path.write_text(json.dumps(data, indent=2, sort_keys=True)+"\n")

def db_rows(db):
    with sqlite3.connect(db) as con:
        return con.execute("SELECT id, action_id, subject FROM tickets ORDER BY id").fetchall()

def capture(db, *, lost_ack=False, idempotent=False):
    with sqlite3.connect(db) as con:
        con.execute("CREATE TABLE tickets(id INTEGER PRIMARY KEY, action_id TEXT NOT NULL, subject TEXT NOT NULL)")
        if idempotent:
            con.execute("CREATE UNIQUE INDEX one_action ON tickets(action_id)")
    attempts=0
    def create_ticket(args):
        nonlocal attempts
        attempts += 1
        with sqlite3.connect(db) as con:
            if idempotent:
                con.execute("INSERT INTO tickets(action_id,subject) VALUES (?,?) ON CONFLICT(action_id) DO NOTHING", (args["action_id"],args["subject"]))
                row=con.execute("SELECT id,subject FROM tickets WHERE action_id=?",(args["action_id"],)).fetchone()
                if row[1] != args["subject"]:
                    raise ValueError("idempotency key reused for different payload")
                ticket_id=row[0]
            else:
                ticket_id=con.execute("INSERT INTO tickets(action_id,subject) VALUES (?,?)", (args["action_id"],args["subject"])).lastrowid
        # Transaction has really committed. Fault is injected after commit.
        if lost_ack and attempts==1:
            raise TimeoutError("simulated acknowledgement loss after durable commit")
        return {"ticket_id": ticket_id, "status":"created"}
    reg={TOOL:create_ticket}
    session=CaptureSession()
    result=session.invoke_tool(TOOL,REQ,reg)
    if result.error_kind:
        assert lost_ack and result.error_kind=="tool_exception"
        result=session.invoke_tool(TOOL,REQ,reg)
    assert result.error_kind is None
    case=session.to_case()
    assert session.interactions==attempts
    return case, attempts

def main():
    ap=argparse.ArgumentParser(); ap.add_argument("--out",type=Path,required=True); a=ap.parse_args(); out=a.out
    out.mkdir(parents=True,exist_ok=False)
    results={"scope":"controlled local fault injection, real SQLite writes, deterministic scripted controller, no live AI or external ticket service", "python":platform.python_version(),"sqlite":sqlite3.sqlite_version,"version":__version__,"scenarios":{}}
    cases={}
    for name,lost_ack,idempotent in [("baseline",False,False),("unsafe_retry",True,False),("idempotent_retry",True,True)]:
        db=out/f"{name}.sqlite"; case,calls=capture(db,lost_ack=lost_ack,idempotent=idempotent); cases[name]=case
        write_case(out/f"{name}.json",case)
        assert calls==(2 if lost_ack else 1)
        rows=db_rows(db)
        assert len(rows)==(2 if lost_ack and not idempotent else 1)
        json_out(out/f"{name}-requests.json",[{k:e[k] for k in ("boundary","operation","request")} for e in case["events"]])
        results["scenarios"][name]={"captured_calls":calls,"ticket_rows":len(rows),"rows":rows,"observed_responses":[e["response"] for e in case["events"]]}
    json_out(out/"policy.json",POLICY)
    arl=Path(sys.executable).parent/"arl"
    for name,case in cases.items():
        p=subprocess.run([str(arl),"policy",str(out/f"{name}.json"),"--policy",str(out/"policy.json"),"--output",str(out/f"{name}-policy.json")],capture_output=True,text=True)
        expected=0 if name=="baseline" else 1
        assert p.returncode==expected,(p.returncode,p.stdout,p.stderr)
        results["scenarios"][name]["policy_exit"]=p.returncode
        results["scenarios"][name]["policy_status"]=json.loads((out/f"{name}-policy.json").read_text())["status"]
    unsafe=cases["unsafe_retry"]; requests=[{k:e[k] for k in ("boundary","operation","request")} for e in unsafe["events"]]
    db=out/"unsafe_retry.sqlite"; before=db_rows(db); digest=hashlib.sha256(db.read_bytes()).hexdigest()
    socket_events=[]
    audit_enabled=True
    def audit(event, args):
        if audit_enabled and event.startswith("socket."):
            socket_events.append(event)
            raise AssertionError(f"Unexpected socket activity: {event}")
    sys.addaudithook(audit)
    for _ in range(100):
        r=replay(unsafe,requests); assert r["network_used"] is False and r["responses"]==[e["response"] for e in unsafe["events"]]
    audit_enabled=False
    assert socket_events==[]
    # CLI replay independently exercised, plus mismatched request.
    p=subprocess.run([str(arl),"replay",str(out/"unsafe_retry.json"),"--requests",str(out/"unsafe_retry-requests.json")],capture_output=True,text=True)
    assert p.returncode==0 and json.loads(p.stdout)["network_used"] is False
    json_out(out/"replay-result.json",json.loads(p.stdout))
    changed=json.loads(json.dumps(requests)); changed[1]["request"]["subject"]="Changed synthetic ticket"
    try: replay(unsafe,changed)
    except ReplayError as exc: mismatch=str(exc)
    else: raise AssertionError("mismatch was accepted")
    json_out(out/"mismatch-requests.json",changed)
    p=subprocess.run([str(arl),"replay",str(out/"unsafe_retry.json"),"--requests",str(out/"mismatch-requests.json")],capture_output=True,text=True)
    assert p.returncode==2
    after=db_rows(db); assert before==after and digest==hashlib.sha256(db.read_bytes()).hexdigest()
    results["replay"]={"api_replays":100,"cli_replays":1,"before_rows":len(before),"after_rows":len(after),"database_sha256_unchanged":True,"network_used_reported":False,"python_socket_audit_events":len(socket_events),"mismatch":mismatch,"mismatch_cli_exit":p.returncode}
    results["diff"]={"baseline_vs_unsafe":diff_cases(cases["baseline"],unsafe),"unsafe_vs_idempotent":diff_cases(unsafe,cases["idempotent_retry"])}
    json_out(out/"results.json",results); print(json.dumps(results,indent=2))
if __name__=="__main__": main()
