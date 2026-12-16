"""Testing mode: static/js/trial.js shows what the trial measured (run through Node on real trials)."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from drillx.fault_injection import ERROR_TYPES, run_trial

ROOT = Path(__file__).resolve().parents[2]
SOURCE = (ROOT / "static" / "js" / "trial.js").read_text(encoding="utf-8")
APP = (ROOT / "static" / "js" / "app.js").read_text(encoding="utf-8")
FILES = [(p.name, p.read_bytes()) for p in sorted((ROOT / "source" / "examples").glob("SYNTHETIC02_UP_*.csv"))]
LABELS = {kind: label for kind, (label, _) in ERROR_TYPES.items()}
FACTOR = 0.599799

needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is not installed")


def trial(kinds, rate=0.02, seed=42, factor=FACTOR):
    result = run_trial(FILES, kinds, rate, seed, gr_factor=factor)
    result.pop("files")
    return {**result, "label": "Synthetic test run"}


def run_js(checks, **values):
    given = "".join(f"const {name} = {json.dumps(value)};\n" for name, value in values.items())
    given += "const esc = v => String(v).replace(/[&<>\"']/g, c => `&#${c.charCodeAt(0)};`);\n"
    result = subprocess.run(["node", "--input-type=module"], capture_output=True, text=True,
                            input=SOURCE + "\n" + given + f"console.log(JSON.stringify({checks}));")
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def report(result):
    return run_js("trialReport(result, {esc, labels})", result=result, labels=LABELS)


def answer(html):
    return re.search(r'class="trial-answer"><strong>(.*?)</strong> <span>(.*?)</span>', html).groups()


@needs_node
def test_all_eleven_types_are_offered_once():
    groups = run_js("groupTypes(types)", types={**LABELS, "later_type": "Something new"})
    keys = [item["key"] for group in groups for item in group["items"]]
    assert len(ERROR_TYPES) == 11 and sorted(keys) == sorted([*ERROR_TYPES, "later_type"])


@needs_node
def test_text_trial_shows_the_counts_of_the_backend():
    result = trial(["text_value"])
    r = result["report"]
    assert (len(r["caught"]), len(r["missed"]), len(r["additional"])) == (6, 0, 0)
    html = report(result)
    assert answer(html) == ("6 of 6", "0 missed, 0 unrelated flags")
    assert "6 ÷ (6 + 0): caught ÷ (caught + missed)" in html
    assert html.count("contains text &#39;n/a&#39; instead of a number.") == 6, "each event carries the detector's words"
    assert "6 warnings were already in the source" in html


@needs_node
@pytest.mark.parametrize("kinds, seed", [(["text_value", "missing_column", "frozen_signal", "depth_repeat"], 7), (["spike"], 3), (["time_reversal"], 11)])
def test_formulas_give_the_score_of_the_backend(kinds, seed):
    result = trial(kinds, seed=seed)
    r = result["report"]
    for line in run_js("scoreLines(report)", report=r):
        expected = r[line["name"].lower()]
        assert line["value"] == f"{expected * 100:.1f}%"
        numbers = line["sum"].split(":")[0].replace("÷", "/")
        assert re.fullmatch(r"[\d+/() ]+", numbers)
        top, bottom = numbers.split("/")
        assert int(top) / sum(int(n) for n in re.findall(r"\d+", bottom)) == pytest.approx(expected)


@needs_node
def test_missed_and_unrelated_events_are_shown_not_hidden():
    result = trial(["text_value"])
    r = result["report"]
    r["missed"] = [r["caught"].pop()]
    r["additional"] = [{"code": "high_speed", "label": "High speed", "sample": 9, "field": "speed_m_min", "explanation": "Too <fast>."}]
    r.update(precision=5 / 6, recall=5 / 6, f1=5 / 6)
    html = report(result)
    assert answer(html) == ("5 of 6", "1 missed, 1 unrelated flag")
    assert 'trial-group missed" open' in html and 'trial-group unrelated" open' in html
    assert "Too &#60;fast&#62;." in html and "<fast>" not in html


@needs_node
def test_a_measured_zero_is_not_the_same_as_not_scored():
    result = trial(["text_value"])
    r = result["report"]
    r["missed"], r["caught"] = r["caught"], []
    r.update(precision=0.0, recall=0.0, f1=0.0)
    zero = report(result)
    assert answer(zero)[0] == "0 of 6" and zero.count("0.0%") == 3 and "not scored" not in zero.lower()
    unscored = report(trial(["spike"], factor=None))
    assert answer(unscored)[0] == "Not scored" and unscored.count(">not scored<") == 3 and "%" not in unscored
    assert "No GR calibration factor for this run" in unscored


@needs_node
def test_a_rejected_file_has_no_score():
    result = trial(["duplicate_id", "text_value"], seed=8)
    html = report(result)
    assert result["report"]["rejected"] and result["report"]["recall"] is None
    assert answer(html) == ("Not scored", "12 errors were planted, then the file was rejected")
    assert "The file was rejected, as it should be" in html and "duplicate sample ID" in html
    assert "%" not in html and "Could not be assessed <b>6</b>" in html and "Reused sample IDs <b>6</b>" in html


def test_the_page_never_scores_by_itself():
    assert not re.search(r"answer_key|\.precision|\.recall", APP), "the report module reads the server's numbers"
    assert "100" not in re.sub(r"value \* 100", "", SOURCE)


def test_any_change_of_the_settings_clears_the_score():
    assert re.search(r"for\(const part of \['#test-types','#test-rate','#test-seed'\]\)\$\(part\)\.addEventListener\('input',\(\)=>\{rateNote\(\);resetTestReport\(\);\}\)", APP)
