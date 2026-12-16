"""Guards for the file reorganisation: old entry points, routes and generator output."""
import filecmp
import importlib
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = ROOT / "source" / "examples"


@pytest.mark.parametrize("module, names", [
    ("drillx.parser", ["DataError", "parse_tfd", "parse_csv", "attach_spectra", "number", "CURVES", "csv_reader"]),
    ("drillx.processing", ["process", "apply", "finite", "DEFAULTS", "CURVES", "DataError"]),
    ("drillx.readers", ["parse_tfd", "parse_csv", "attach_spectra"]),
    ("drillx.readers.tfd", ["parse_tfd"]),
    ("drillx.readers.csv", ["parse_csv", "attach_spectra"]),
    ("drillx.corrections", ["process", "apply"]),
    ("drillx.exports", ["table_csv", "spectrum_csv", "xyz_bytes", "bundle", "audit"]),
    ("server", ["Handler", "create", "load", "save", "table_csv", "spectrum_csv", "xyz_bytes", "bundle", "main"]),
], ids=lambda value: value if isinstance(value, str) else "names")
def test_public_import_paths_remain_available(module, names):
    loaded = importlib.import_module(module)
    for name in names:
        assert hasattr(loaded, name), f"{module}.{name} is missing"


def test_compatibility_modules_share_one_implementation():
    from drillx import parser, processing, readers, corrections
    assert parser.parse_tfd is readers.parse_tfd
    assert parser.DataError is readers.DataError
    assert processing.process is corrections.process


def test_html_references_existing_static_files():
    import server
    html = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
    links = re.findall(r'(?:href|src)="(/[^"]*)"', html)
    assert {"/css/styles.css", "/js/app.js", "/images/favicon.svg"} <= set(links)
    for link in links:
        if link == "/":
            continue
        assert link in server.STATIC_FILES, link
        assert (server.STATIC_DIR / server.STATIC_FILES[link]).is_file(), link


def test_every_static_route_points_to_a_file():
    import server
    for route, relative in server.STATIC_FILES.items():
        assert (server.STATIC_DIR / relative).is_file(), route


def test_generator_reproduces_committed_example_bytes(tmp_path):
    result = subprocess.run([sys.executable, str(ROOT / "scripts" / "generate_synthetic_acquisition.py"),
                             "--output", str(tmp_path)], capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stderr
    names = sorted(p.name for p in EXAMPLES.iterdir() if p.is_file() and p.name != ".gitignore")
    assert sorted(p.name for p in tmp_path.iterdir()) == names
    match, mismatch, errors = filecmp.cmpfiles(EXAMPLES, tmp_path, names, shallow=False)
    assert mismatch == [] and errors == []


def test_legacy_generator_command_still_runs(tmp_path):
    result = subprocess.run([sys.executable, str(ROOT / "scripts" / "generate_example.py"),
                             "--output", str(tmp_path)], capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stderr
    assert filecmp.cmp(EXAMPLES / "SYNTHETIC02_UP_measurements.csv",
                       tmp_path / "SYNTHETIC02_UP_measurements.csv", shallow=False)


def test_test_file_names_are_unique():
    names = [p.name for p in (ROOT / "tests").rglob("test_*.py")]
    assert len(names) == len(set(names)), names


def test_readme_describes_current_replay_and_testing_mode():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "Live acquisition/replay" not in text  # replay exists; only live hardware is future work
    assert "Recorded replay" in text and "Testing mode" in text
    assert "/home/rraida" not in text
    for module in ("replay.py", "fault_injection.py", "quality_control.py", "exports.py"):
        assert module in text


@pytest.mark.parametrize("path", ["README.md", "docs/project-specification.md",
                                  "docs/spectral-gamma-specification.md"])
def test_documentation_has_no_stale_paths(path):
    text = (ROOT / path).read_text(encoding="utf-8")
    for stale in ("PROJECT_SPEC.md", "TASK2_implementation_spec.md", "tests/test_workflow.py",
                  "static/app.js", "static/styles.css"):
        assert stale not in text, f"{path} mentions {stale}"
