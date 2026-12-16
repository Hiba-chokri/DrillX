"""Static checks of the browser code for issues that previously reached the UI.

These complement the headless-browser walkthrough, which needs a local
Chromium. They run anywhere pytest runs.
"""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

import server

ROOT = Path(__file__).resolve().parents[2]
APP = (ROOT / "static" / "js" / "app.js").read_text(encoding="utf-8")
HTML = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
CSS = (ROOT / "static" / "css" / "styles.css").read_text(encoding="utf-8")


def _function(name):
    match = re.search(r"(?:async )?function " + name + r"\([^)]*\) \{\n(.*?)\n\}\n", APP, re.S)
    assert match, name
    return match[1]


def test_every_element_id_used_by_the_script_exists():
    used = set()
    for name in ("app.js", "preview.js", "log-view.js", "notice.js", "correct.js", "trial.js"):
        used |= set(re.findall(r"\$\('#([a-z0-9-]+)", (ROOT / "static" / "js" / name).read_text(encoding="utf-8")))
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
    trial = (ROOT / "static" / "js" / "trial.js").read_text(encoding="utf-8")
    body = re.search(r"export const pct = value => (.*?);\n", trial)[1]
    assert "not scored" in body and "Number.isFinite" in body


def test_data_origin_badge_is_rendered():
    assert 'id="data-origin"' in HTML
    assert "not field measurements" in APP


def test_stylesheet_is_well_formed():
    assert CSS.count("{") == CSS.count("}")
    assert CSS.endswith("\n")
    for selector in (".test-error", ".test-progress", ".replay-bar", ".status-tag", ".origin-badge"):
        assert selector in CSS


@pytest.mark.parametrize("name", ["workspace.css", "review.css", "correct.css", "trial.css"])
def test_other_stylesheets_are_well_formed(name):
    css = (ROOT / "static" / "css" / name).read_text(encoding="utf-8")
    assert css.count("{") == css.count("}")
    assert css.endswith("\n")


def test_every_local_asset_url_is_served():
    static = ROOT / "static"
    referenced = set(re.findall(r"""(?:src|href)="(/(?:css|js)/[^"?#]+)""", HTML))
    for script in (static / "js").glob("*.js"):
        for target in re.findall(r"""(?:from\s*|import\s*\(?\s*)['"](\.{1,2}/[^'"]+\.js)['"]""", script.read_text(encoding="utf-8")):
            referenced.add("/js/" + Path(target).name)
    assert referenced - set(server.STATIC_FILES) == set()


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is not installed")
def test_preview_joins_packets_by_sample_and_depth():
    source = (ROOT / "static" / "js" / "waterfall.js").read_text(encoding="utf-8")
    checks = """
    const rows = [{sample: 2, depth_m: 1}, {sample: 1, depth_m: 1.05}, {sample: 0, depth_m: 1.1}];
    const full = Array(CHANNELS).fill(1);
    const packets = [{sample: 0, depth_m: 1.1, spectrum: null}, {sample: 1, depth_m: 1.05, spectrum: full},
                     {sample: 2, depth_m: 1, spectrum: full}];
    const refused = change => {
      const copy = packets.map(p => ({...p})); change(copy);
      try { joinSpectra(rows, copy); } catch { return true; } return false;
    };
    console.log(JSON.stringify({
      missing: joinSpectra(rows, packets).get(0), sample: joinSpectra(rows, packets).get(2).length,
      refused: [refused(p => { p[1].depth_m += .01; }), refused(p => { p[1].sample = 7; }), refused(p => { p.pop(); }),
                refused(p => { p[1].spectrum = [1, 2]; }), refused(p => { p[1].spectrum = full.map(() => -1); })],
      nearest: [-5, 1.02, 1.03, 99].map(depth => nearestRow(rows, depth)),
    }));"""
    result = subprocess.run(["node", "--input-type=module"], input=source + checks, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == {"missing": None, "sample": 512, "refused": [True] * 5, "nearest": [0, 0, 1, 2]}


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is not installed")
@pytest.mark.parametrize("name", ["app.js", "preview.js", "waterfall.js", "log-view.js", "notice.js", "correct.js", "trial.js"])
def test_javascript_syntax(name):
    result = subprocess.run(["node", "--check", str(ROOT / "static" / "js" / name)], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
