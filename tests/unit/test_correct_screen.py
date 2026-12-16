"""Correct: the helpers exported by static/js/correct.js (run through Node) and how the page uses them."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from drillx.corrections import preview, run
from drillx.ingest import load_files

ROOT = Path(__file__).resolve().parents[2]
JS = ROOT / "static" / "js"
SOURCE = (JS / "correct.js").read_text(encoding="utf-8")
APP = (JS / "app.js").read_text(encoding="utf-8")
HTML = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
CSS = (ROOT / "static" / "css" / "correct.css").read_text(encoding="utf-8")

needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is not installed")


def run_js(checks, **values):
    given = "".join(f"const {name} = {json.dumps(value)};\n" for name, value in values.items())
    result = subprocess.run(["node", "--input-type=module"], capture_output=True, text=True, cwd=JS,
                            input=SOURCE + "\n" + given + f"console.log(JSON.stringify({checks}));")
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


@pytest.fixture(scope="module")
def synthetic():
    files = [(p.name, p.read_bytes()) for p in sorted((ROOT / "source" / "examples").glob("SYNTHETIC02_UP_*.csv"))]
    return load_files(files, gr_factor=0.599799)


@needs_node
def test_sample_120_shows_two_different_estimates(synthetic):
    row = synthetic["raw"][120]
    assert (row["sample"], row["counts"], row["live_s"]) == (120, 479, 1.473754)
    got = run_js("[fromCounts(row, .599799), exact(Number(fromCounts(row, .599799).value.toFixed(8))), exact(row.GR_API)]", row=row)
    assert round(got[0]["value"], 8) == 194.94686427 and got[0]["tolerance"] == pytest.approx(0.9747, abs=1e-4)
    assert got[1:] == ["194.94686427", "779.78745708"]
    suggestion = next(s for s in preview(synthetic) if s["sample"] == 120)
    assert round(suggestion["suggested"], 2) == 178.63


@needs_node
def test_local_check_agrees_with_the_server(synthetic):
    order = sorted(range(301), key=lambda i: (synthetic["raw"][i]["depth_m"], i))
    for item in preview(synthetic):
        got = run_js("localCheck(around(order, order.indexOf(index)).map(i => values[i]))", order=order, index=item["index"],
                     values=[r[item["field"]] for r in synthetic["raw"]]) if item["sample"] in (120, 60, 299, 13) else None
        if got:
            assert got["median"] == pytest.approx(item["suggested"], rel=1e-12)
            assert got["mad"] == pytest.approx(item["local_mad"], rel=1e-9)
            assert abs(item["original"] - got["median"]) > got["limit"]


@needs_node
def test_counts_are_not_used_when_the_packet_or_factor_is_missing():
    rows = [{"counts": None, "live_s": None}, {"counts": 5, "live_s": 0}, {"counts": 5.5, "live_s": 1}, {"counts": -1, "live_s": 1}, {"counts": 5, "live_s": 1}]
    got = run_js("[...rows.map(r => fromCounts(r, 2)), fromCounts(rows[4], null)]", rows=rows)
    assert [g.get("why") for g in got] == ["no packet", "unusable packet", "unusable packet", "unusable packet", None, "no factor"]
    assert [g["value"] for g in got] == [None, None, None, None, 10, None]


@needs_node
def test_a_cell_has_one_decision_and_keep_clears_it():
    draft = {"edits": [{"sample": 1, "field": "K_pct", "value": 2, "reason": "a"}], "approvals": [{"sample": 2, "field": "K_pct", "value": 3}]}
    got = run_js("""[decide(draft, 2, 'K_pct', {choice: 'manual', value: 9, reason: 'b'}), decide(draft, 1, 'K_pct', {choice: 'median', value: 5}),
      decide(draft, 1, 'K_pct', {choice: 'keep'}), decide(draft, 1, 'U_ppm', {choice: 'keep'})]""", draft=draft)
    assert [len(d["edits"]) for d in got] == [2, 0, 0, 1]
    assert [len(d["approvals"]) for d in got] == [0, 2, 1, 1]
    assert got[0]["edits"][1] == {"sample": 2, "field": "K_pct", "value": 9, "reason": "b"}


@needs_node
def test_pending_is_the_difference_from_the_saved_revision():
    saved = {"edits": [{"sample": 1, "field": "K_pct", "value": 2, "reason": "a", "original": 1}, {"sample": 3, "field": "K_pct", "value": 4, "reason": "c"}],
             "approvals": [{"sample": 2, "field": "K_pct", "value": 3, "reason": "x", "original": 8}]}
    same = {"edits": [{"sample": 1, "field": "K_pct", "value": 2, "reason": "a"}, {"sample": 3, "field": "K_pct", "value": 4, "reason": "c"}],
            "approvals": [{"sample": 2, "field": "K_pct", "value": 3}]}
    other = {"edits": [{"sample": 1, "field": "K_pct", "value": 2, "reason": "new"}, {"sample": 1, "field": "U_ppm", "value": 2, "reason": "a"}], "approvals": []}
    got = run_js("[draftChanges(same, saved), draftChanges(other, saved).map(c => [c.kind, c.sample, c.field, c.change])]", saved=saved, same=same, other=other)
    assert got[0] == []
    assert sorted(got[1]) == sorted([["edits", 1, "K_pct", "changed"], ["edits", 1, "U_ppm", "added"], ["edits", 3, "K_pct", "removed"], ["approvals", 2, "K_pct", "removed"]])


@needs_node
def test_issue_types_without_a_curve_are_reviewable_but_not_editable(synthetic):
    issues = run(synthetic)[3]["issues"] + [{"code": "absent_column", "field": "GR_API", "index": None}, {"code": "repeated_depth", "field": "depth_m", "index": 3}]
    got = run_js("issues.map(issueTarget)", issues=issues)
    assert [(i["code"], g["editable"], g["recorded"], g["sequence"]) for i, g in zip(issues, got)] == [
        ("negative_value", True, "K_pct", False), ("missing_value", True, "U_ppm", False), ("gr_mismatch", True, "GR_API", False),
        ("high_chi2", False, "chi2", False), ("high_speed", False, "speed_m_min", False), ("missing_packet", False, "counts", False),
        ("absent_column", False, "GR_API", False), ("repeated_depth", False, "depth_m", True)]


@needs_node
def test_labels_are_words_not_file_keys():
    assert run_js("['Negative K_pct', 'K_pct is negative.', 'Negative Th_ppm_err', 'counts, live_s, dead_s not recorded'].map(plain)") == [
        "Negative potassium", "Potassium is negative.", "Negative thorium uncertainty", "Counts, live time, dead time not recorded"]


@needs_node
def test_neighbours_stop_at_the_ends_of_the_log():
    assert run_js("[around([5,6,7,8,9], 0), around([5,6,7,8,9], 4), around([0,1,2,3,4,5,6,7,8], 4)]") == [[5, 6, 7, 8], [6, 7, 8, 9], [1, 2, 3, 4, 5, 6, 7]]
    assert run_js("[localCheck([1, null]), median([4, 1, 3, 2])]") == [None, 2.5]


def test_keep_original_is_the_starting_choice():
    radios = re.findall(r'<input type="radio" name="decision"[^>]*>', HTML)
    assert [re.search(r'value="(\w+)"', r)[1] for r in radios] == ["keep", "median", "manual"]
    assert ["checked" in r for r in radios] == [True, False, False]


def test_pending_and_applied_are_separate_and_reset_mentions_the_history():
    assert HTML.index('id="pending-list"') < HTML.index('id="applied-list"') < HTML.index('id="history-list"')
    assert "A reset adds a revision. The history stays." in HTML
    assert "group('Manual edits'" in SOURCE and "group('Spike replacements you chose'" in SOURCE


def test_a_replacement_is_only_added_by_the_decision_form():
    assert SOURCE.count("decide(draft(), sample, field") == 2, "one forecast, one add"
    assert "$('#decision-form').addEventListener('submit', add)" in SOURCE
    assert "approvals.push" not in APP


def test_open_choices_block_apply_and_generate():
    body = re.search(r"async function applyCorrections\(reset=false\) \{\n(.*?)\n\}\n", APP, re.S)[1]
    assert body.index("correct.unfinished()") < body.index("/process`")
    assert APP.count("if(unsaved() && !await applyCorrections())return;") == 1
    assert "el.dataset.step==='export' && unsaved() && !await applyCorrections()" in APP


def test_one_place_decides_and_review_links_to_it():
    assert 'id="edit-dialog"' not in HTML and 'id="suggestions-body"' not in HTML
    assert 'id="open-spikes"' in HTML and "data-decide" in APP


def test_the_screen_is_hidden_elsewhere():
    assert ".decide, .ledger {display: none}" in CSS
    for rule in re.findall(r"^\[data-screen[^\]]*\]", CSS, re.M):
        assert rule == '[data-screen="correct"]'
