"""Command-line options of server.py: --host (default loopback) and --port."""
import json
import re
import subprocess
import sys
from pathlib import Path
from urllib.request import urlopen

import pytest

import server

ROOT = Path(__file__).resolve().parents[2]


def test_defaults_bind_loopback_port_8000():
    args = server.parse_args([])
    assert (args.host, args.port) == ("127.0.0.1", 8000)


def test_host_and_port_can_be_set():
    args = server.parse_args(["--host", "0.0.0.0", "--port", "8001"])
    assert (args.host, args.port) == ("0.0.0.0", 8001)


@pytest.mark.parametrize("argv", [["--port", "70000"], ["--port", "-1"], ["--port", "abc"], ["--host", ""],
                                  ["--host", "   "]], ids=["port_too_high", "port_negative", "port_text",
                                                           "empty_host", "blank_host"])
def test_invalid_options_are_rejected(argv, capsys):
    with pytest.raises(SystemExit) as error:
        server.parse_args(argv)
    assert error.value.code == 2
    assert "error" in capsys.readouterr().err


def test_default_server_listens_on_loopback_only():
    import inspect
    defaults = inspect.signature(server.create_server).parameters
    assert defaults["host"].default == "127.0.0.1" and defaults["port"].default == 8000
    # Bind the default host on a free port: port 8000 may legitimately be in use (e.g. by `make up`).
    httpd = server.create_server(port=0)
    try:
        assert httpd.server_address[0] == "127.0.0.1"
    finally:
        httpd.server_close()


def test_explicit_host_is_used():
    httpd = server.create_server("0.0.0.0", 0)
    try:
        assert httpd.server_address[0] == "0.0.0.0"
        assert httpd.server_address[1] > 0
    finally:
        httpd.server_close()


def _launch(tmp_path, *argv):
    """Run server.main() in a child process with data folders redirected to tmp_path."""
    code = (f"import sys; sys.path.insert(0, {str(ROOT)!r}); import server; from pathlib import Path; "
            f"server.DATA_DIR = Path({str(tmp_path / 'datasets')!r}); "
            f"server.TEST_RUNS_DIR = Path({str(tmp_path / 'test-runs')!r}); "
            f"sys.exit(server.main({list(argv)!r}))")
    return subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


@pytest.mark.http
def test_native_start_prints_url_and_answers_health(tmp_path):
    process = _launch(tmp_path, "--port", "0")
    try:
        line = process.stdout.readline()
        match = re.search(r"http://localhost:(\d+)", line)
        assert match, line
        with urlopen(f"http://127.0.0.1:{match[1]}/api/health", timeout=5) as response:
            assert response.status == 200 and json.load(response) == {"status": "ok"}
        assert (tmp_path / "datasets").is_dir()
    finally:
        process.terminate()
        process.wait(timeout=10)


@pytest.mark.http
def test_occupied_port_gives_a_clear_error(tmp_path):
    busy = server.create_server("127.0.0.1", 0)
    try:
        process = _launch(tmp_path, "--port", str(busy.server_address[1]))
        _, err = process.communicate(timeout=10)
        assert process.returncode == 1
        assert "could not listen" in err and "--port" in err
    finally:
        busy.server_close()


@pytest.mark.http
def test_all_interfaces_mode_warns_about_exposure(tmp_path):
    process = _launch(tmp_path, "--host", "0.0.0.0", "--port", "0")
    try:
        line = process.stdout.readline()
        assert "0.0.0.0" in line
        assert "no login" in process.stdout.readline().lower()
    finally:
        process.terminate()
        process.wait(timeout=10)
