"""Reading formatters exported by static/js/log-view.js (run through Node) and how app.js uses them."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
MODULE = ROOT / "static" / "js" / "log-view.js"
APP = (ROOT / "static" / "js" / "app.js").read_text(encoding="utf-8")

needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is not installed")


def run_js(checks):
    result = subprocess.run(["node", "--input-type=module"], capture_output=True, text=True,
                            input=MODULE.read_text(encoding="utf-8") + "\n" + checks)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


@needs_node
def test_brief_reading_marks_missing_values_and_scales_decimals_with_magnitude():
    got = run_js("""console.log(JSON.stringify([null, undefined, NaN, Infinity, -Infinity, 0, 1842.4, -1842.4, 157.34,
      -157.34, 100, 99.994, -0.4, 0.004, 1000].map(briefReading)));""")
    assert got == ["No reading"] * 5 + ["0.00", "1,842", "-1,842", "157.3", "-157.3", "100.0", "99.99", "-0.40",
                                       "0.00", "1,000"]


@needs_node
def test_brief_reading_never_shows_none_for_a_missing_value():
    got = run_js("console.log(JSON.stringify([null, undefined, NaN].map(briefReading)));")
    assert "None" not in " ".join(got) and set(got) == {"No reading"}


@needs_node
def test_reading_cell_missing_is_a_dash_with_screen_reader_text():
    got = run_js("console.log(JSON.stringify([null, undefined, NaN, Infinity].map(v => readingCell(v))));")
    assert got == ['<span aria-hidden="true">—</span><span class="sr-only">No reading</span>'] * 4


@needs_node
def test_reading_cell_numbers_use_two_decimals_and_zero_is_a_reading():
    got = run_js("console.log(JSON.stringify([1842.014, 0, -0.4, 157.3].map(v => readingCell(v))));")
    assert got == ["1,842.01", "0.00", "-0.40", "157.30"]
    assert run_js("console.log(JSON.stringify(readingCell(0.5, 4)));") == "0.5000"


def test_selected_bar_uses_brief_reading_and_has_no_none_fallback():
    assert ":'None';" not in APP
    assert "briefReading(" in APP
    bar = re.search(r"\$\('#selected-bar'\)\.innerHTML=.*", APP)[0]
    assert "briefReading(" in bar


def test_data_table_issue_and_change_tables_explain_a_missing_reading():
    table = re.search(r"function renderTable\(\) \{\n.*?\n\}\n", APP, re.S)[0]
    assert "readingCell(r[c.key])" in table and "fmt(r[c.key])" not in table
    assert "return readingCell(null)" in re.search(r"function issueValue.*?\n\}\n", APP, re.S)[0]
    assert "readingCell(c.original,4)" in APP and "c.original==null?'—'" not in APP


def test_packet_values_of_a_missing_packet_say_no_reading():
    detail = re.search(r"\$\('#sample-detail'\)\.innerHTML=.*", APP)[0]
    assert detail.count("'No reading'") == 3 and "'—'" not in detail


@needs_node
def test_issue_table_says_no_reading_for_a_missing_original():
    source = re.search(r"function issueValue.*?\n\}\n", APP, re.S)[0]
    got = run_js("const esc = String;\n" + source + "console.log(JSON.stringify([null, undefined, '', 0, 'x9'].map(issueValue)));")
    assert got[0] == got[1] == '<span aria-hidden="true">—</span><span class="sr-only">No reading</span>'
    assert got[2:] == ["Empty", "0.0000", "“x9”"]
