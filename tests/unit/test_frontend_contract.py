"""Static checks of the browser code for issues that previously reached the UI.

These complement the headless-browser walkthrough, which needs a local
Chromium. They run anywhere pytest runs.
"""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
APP = (ROOT / "static" / "js" / "app.js").read_text(encoding="utf-8")
HTML = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
CSS = (ROOT / "static" / "css" / "styles.css").read_text(encoding="utf-8")


def _function(name):
    match = re.search(r"(?:async )?function " + name + r"\([^)]*\) \{\n(.*?)\n\}\n", APP, re.S)
    assert match, name
    return match[1]


def test_every_element_id_used_by_the_script_exists():
    used = set(re.findall(r"\$\('#([a-z0-9-]+)", APP))
    defined = set(re.findall(r'id="([a-z0-9-]+)"', HTML))
    assert used - defined == set()
    assert len(re.findall(r'id="([a-z0-9-]+)"', HTML)) == len(defined), "duplicate element IDs"


def test_test_run_clears_previous_report_before_request():
    body = _function("runTest")
    assert body.index("resetTestReport(") < body.index("api('/api/test-mode'")


def test_stale_responses_are_ignored():
    body = _function("runTest")
    assert "const run=testRun" in body
    assert body.count("if(run!==testRun)return") == 2


def test_failure_is_shown_in_dialog_and_controls_restored():
    body = _function("runTest")
    assert "catch(error)" in body and "#test-report" in body.split("catch(error)")[1]
    assert "No score is shown" in body
    assert "finally" in body and "el.disabled=false" in body.split("finally")[1]


def test_dataset_change_and_source_change_reset_report():
    assert re.search(r"data\.id!==state\.testDatasetId\)\{state\.testDatasetId=data\.id;resetTestReport\(\);\}", APP)
    assert "$('#test-source').addEventListener('change',()=>resetTestReport())" in APP


def test_unmeasured_scores_are_not_shown_as_percentages():
    body = re.search(r"function pct\(value\)\{(.*?)\}\n", APP)[1]
    assert "not scored" in body and "Number.isFinite" in body


def test_data_origin_badge_is_rendered():
    assert 'id="data-origin"' in HTML
    assert "not field measurements" in APP


def test_stylesheet_is_well_formed():
    assert CSS.count("{") == CSS.count("}")
    assert CSS.endswith("\n")
    for selector in (".test-error", ".test-progress", ".replay-bar", ".status-tag", ".origin-badge"):
        assert selector in CSS


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is not installed")
def test_javascript_syntax():
    result = subprocess.run(["node", "--check", str(ROOT / "static" / "js" / "app.js")], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
