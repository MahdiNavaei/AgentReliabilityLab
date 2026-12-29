"""Loopback-only, session-protected local workbench API."""
from __future__ import annotations

import hmac
import http.cookies
import json
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit
from uuid import UUID

from .core import CaseError, MAX_CASE_BYTES, diff_cases, import_case, loads_json, make_case, read_case, replay, validate_case, write_case
from .policy import evaluate

MAX_REQUEST_BYTES = 1_048_576
_ASSETS = {"app.css": ("text/css; charset=utf-8", "app.css"),
           "app.js": ("text/javascript; charset=utf-8", "app.js")}


class WorkbenchServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    request_queue_size = 32

    def __init__(self, store: Path, port: int):
        self.store = store
        self.session_secret = secrets.token_urlsafe(32)
        self.csrf_token = secrets.token_urlsafe(32)
        self._worker_slots = threading.BoundedSemaphore(32)
        super().__init__(("127.0.0.1", port), _WorkbenchHandler)

    def process_request(self, request: Any, client_address: Any) -> None:
        if not self._worker_slots.acquire(blocking=False):
            try:
                request.settimeout(1.0)
                request.sendall(b"HTTP/1.1 503 Service Unavailable\r\nConnection: close\r\nContent-Length: 0\r\n\r\n")
            except OSError:
                pass
            finally:
                request.close()
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self._worker_slots.release()
            raise

    def process_request_thread(self, request: Any, client_address: Any) -> None:
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._worker_slots.release()


class _WorkbenchHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server: WorkbenchServer

    def setup(self) -> None:
        super().setup()
        self.connection.settimeout(5.0)

    def log_message(self, _format: str, *args: Any) -> None:
        # Requests may contain user data. Keep the local server quiet.
        return

    def _send(self, status: int, data: bytes, content_type: str, *, cookie: bool = False) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.close_connection = True
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'")
        if cookie:
            self.send_header("Set-Cookie", f"arl_session={self.server.session_secret}; HttpOnly; SameSite=Strict; Path=/; Max-Age=28800")
        self.end_headers()
        self.wfile.write(data)

    def _json(self, status: int, data: Any) -> None:
        self._send(status, json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8"),
                   "application/json; charset=utf-8")

    def _error(self, status: int, message: str) -> None:
        self._json(status, {"error": message})

    def _host_ok(self) -> bool:
        return hmac.compare_digest(self.headers.get("Host", ""), f"127.0.0.1:{self.server.server_port}")

    def _session_ok(self) -> bool:
        try:
            cookies = http.cookies.SimpleCookie()
            cookies.load(self.headers.get("Cookie", ""))
            supplied = cookies["arl_session"].value
        except (KeyError, http.cookies.CookieError):
            return False
        return hmac.compare_digest(supplied, self.server.session_secret)

    def _read_authorized(self) -> bool:
        origin = self.headers.get("Origin")
        origin_ok = origin is None or hmac.compare_digest(
            origin, f"http://127.0.0.1:{self.server.server_port}")
        fetch_site = self.headers.get("Sec-Fetch-Site")
        fetch_site_ok = fetch_site is None or fetch_site in ("same-origin", "none")
        return self._session_ok() and origin_ok and fetch_site_ok

    def _write_authorized(self) -> bool:
        origin_ok = hmac.compare_digest(self.headers.get("Origin", ""),
                                        f"http://127.0.0.1:{self.server.server_port}")
        csrf_ok = hmac.compare_digest(self.headers.get("X-ARL-CSRF", ""), self.server.csrf_token)
        return self._session_ok() and origin_ok and csrf_ok

    def _read_body(self) -> Any:
        if self.headers.get_content_type() != "application/json":
            raise CaseError("request content type must be application/json")
        raw_length = self.headers.get("Content-Length")
        if raw_length is None or not raw_length.isdigit() or len(raw_length) > 10:
            raise CaseError("request must include a valid Content-Length")
        length = int(raw_length)
        if length > MAX_REQUEST_BYTES:
            raise _RequestTooLarge
        data = self.rfile.read(length)
        if len(data) != length:
            raise CaseError("request body is incomplete")
        return loads_json(data, max_bytes=MAX_REQUEST_BYTES)

    def _case_path(self, case_id: str) -> Path:
        if self.server.store.is_symlink():
            raise CaseError("refusing symlink case store")
        try:
            safe_id = str(UUID(case_id))
        except (ValueError, TypeError, AttributeError) as exc:
            raise CaseError("case ID is invalid") from exc
        target = self.server.store / f"{safe_id}.json"
        if target.is_symlink() or not target.is_file():
            raise FileNotFoundError
        return target

    def _read_case(self, case_id: str) -> dict[str, Any]:
        return read_case(self._case_path(case_id))

    def do_GET(self) -> None:
        if not self._host_ok():
            self._error(421, "Host is not allowed")
            return
        try:
            path = urlsplit(self.path).path
            if path == "/":
                asset = (Path(__file__).parent / "web" / "index.html").read_bytes()
                self._send(200, asset, "text/html; charset=utf-8", cookie=True)
            elif path.startswith("/assets/"):
                name = path.removeprefix("/assets/")
                if name not in _ASSETS:
                    self._error(404, "Asset not found")
                    return
                content_type, filename = _ASSETS[name]
                data = (Path(__file__).parent / "web" / filename).read_bytes()
                self._send(200, data, content_type)
            elif path.startswith("/api/") and not self._read_authorized():
                self._error(403, "Same-origin session authorization required")
            elif path == "/api/session":
                self._json(200, {"csrf_token": self.server.csrf_token})
            elif path == "/api/cases":
                self._json(200, {"cases": self._list_cases()})
            elif path.startswith("/api/cases/"):
                case_id = path.removeprefix("/api/cases/")
                self._json(200, self._read_case(case_id))
            else:
                self._error(404, "Route not found")
        except FileNotFoundError:
            self._error(404, "Case not found")
        except CaseError as exc:
            self._error(400, str(exc))
        except Exception:
            self._error(500, "Workbench could not complete the request")

    def _list_cases(self) -> list[dict[str, Any]]:
        if self.server.store.is_symlink():
            raise CaseError("refusing symlink case store")
        summaries: list[dict[str, Any]] = []
        for path in self.server.store.glob("*.json"):
            if path.is_symlink() or len(summaries) >= 1000:
                continue
            try:
                case = read_case(path)
                stat = path.stat()
            except (OSError, CaseError):
                continue
            summaries.append({
                "case_id": case["case_id"], "provenance": case["provenance"]["kind"],
                "mode": case["mode"], "event_count": len(case["events"]),
                "tool_calls_observed": sum(event["boundary"] == "tool" for event in case["events"]),
                "stored_at": int(stat.st_mtime), "stored_order": str(stat.st_ctime_ns),
            })
        return summaries

    def do_POST(self) -> None:
        if not self._host_ok():
            self._error(421, "Host is not allowed")
            return
        if not self._write_authorized():
            self._error(403, "Same-origin session authorization required")
            return
        try:
            body = self._read_body()
            path = urlsplit(self.path).path
            if path == "/api/demo":
                if not isinstance(body, dict) or set(body) != {"variant"} or body["variant"] not in ("baseline", "candidate"):
                    raise CaseError("demo request must specify a supported variant")
                variant = body["variant"]
                case = make_case([
                    {"boundary": "model", "operation": "chat.completions",
                     "request": {"messages": [{"role": "user", "content": "Find a synthetic order"}]},
                     "response": {"tool": "lookup_order", "arguments": {"order_id": "DEMO-104"}}},
                    {"boundary": "tool", "operation": "lookup_order", "request": {"order_id": "DEMO-104"},
                     "response": {"status": "shipped" if variant == "baseline" else "delayed",
                                  "source": "synthetic workbench fixture"}},
                ], source="workbench-demo", provenance="synthetic")
                target = self.server.store / f"{case['case_id']}.json"
                write_case(target, case)
                self._json(201, {"case_id": case["case_id"], "provenance": "synthetic"})
            elif path == "/api/import":
                if not isinstance(body, dict) or set(body) != {"case"}:
                    raise CaseError("import body must contain one case object")
                case = body["case"]
                validate_case(case)
                target = self.server.store / f"{case['case_id']}.json"
                write_case(target, case)
                self._json(201, {"case_id": case["case_id"], "provenance": case["provenance"]["kind"]})
            elif path == "/api/replay":
                if not isinstance(body, dict) or set(body) != {"case_id", "requests"}:
                    raise CaseError("replay body has unsupported fields")
                self._json(200, replay(self._read_case(body["case_id"]), body["requests"]))
            elif path == "/api/diff":
                if not isinstance(body, dict) or set(body) != {"baseline_id", "candidate_id"}:
                    raise CaseError("compare body has unsupported fields")
                result = diff_cases(self._read_case(body["baseline_id"]), self._read_case(body["candidate_id"]))
                self._json(200, result)
            elif path == "/api/policy":
                if not isinstance(body, dict) or set(body) != {"case_id", "policy"}:
                    raise CaseError("policy body has unsupported fields")
                self._json(200, evaluate(self._read_case(body["case_id"]), body["policy"]))
            else:
                self._error(404, "Route not found")
        except _RequestTooLarge:
            self._error(413, "Request exceeds the 1 MiB limit")
        except FileNotFoundError:
            self._error(404, "Case not found")
        except CaseError as exc:
            self._error(400, str(exc))
        except Exception:
            self._error(500, "Workbench could not complete the request")

    def do_OPTIONS(self) -> None:
        self._error(403, "Cross-origin requests are not allowed")


class _RequestTooLarge(Exception):
    pass


def make_server(store: str | Path, port: int = 8765) -> WorkbenchServer:
    if type(port) is not int or not 0 <= port <= 65535:
        raise CaseError("port must be between 0 and 65535")
    root = Path(store).expanduser()
    if root.is_symlink():
        raise CaseError("refusing symlink case store")
    try:
        root.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise CaseError("cannot create case store") from exc
    return WorkbenchServer(root, port)


def serve(store: str | Path, port: int = 8765) -> None:
    server = make_server(store, port)
    print(f"AgentReliabilityLab workbench: http://127.0.0.1:{server.server_port}")
    print("Local-only. Press Ctrl+C to stop.")
    try:
        server.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        print("\nWorkbench stopped.")
    finally:
        server.server_close()
