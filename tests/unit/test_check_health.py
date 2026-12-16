"""scripts/check_health.py, used by `make health`, `make up` and `make check`."""
import json
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

import server

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import check_health  # noqa: E402


def _serve(handler):
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    return httpd, f"http://127.0.0.1:{httpd.server_port}"


def _fake(status, body):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            payload = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *args):
            pass
    return Handler


@pytest.mark.http
def test_real_drillx_server_is_healthy():
    httpd, base = _serve(server.Handler)
    try:
        assert check_health.check(base) == (True, f"Healthy: {base}")
    finally:
        httpd.shutdown()
        httpd.server_close()


@pytest.mark.http
@pytest.mark.parametrize("status, body, reason", [
    (503, {"status": "ok"}, "HTTP 503"), (200, {"status": "starting"}, "expected"),
    (200, b"<html>", "did not return JSON"), (200, [], "expected"),
], ids=["http_503", "wrong_status_text", "not_json", "wrong_type"])
def test_unhealthy_answers_are_rejected(status, body, reason):
    httpd, base = _serve(_fake(status, body))
    try:
        healthy, message = check_health.check(base)
        assert healthy is False and reason in message
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_unreachable_server_fails_quickly_without_traceback():
    probe = server.create_server("127.0.0.1", 0)
    port = probe.server_address[1]
    probe.server_close()  # nothing listens on this port now
    result = subprocess.run([sys.executable, str(ROOT / "scripts" / "check_health.py"), f"http://127.0.0.1:{port}",
                             "--timeout", "2"], capture_output=True, text=True, timeout=30)
    assert result.returncode == 1
    assert "not reachable" in result.stderr and "Traceback" not in result.stderr
