"""Pure helpers exported by static/js/log-view.js, run through Node (no DOM needed)."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

import server

ROOT = Path(__file__).resolve().parents[2]
MODULE = ROOT / "static" / "js" / "log-view.js"

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is not installed")


def run_js(checks, data=None):
    """Evaluate `checks` (JS that ends in console.log(JSON.stringify(...))) after the module source."""
    prelude = f"const DATA = {json.dumps(data)};\n" if data is not None else ""
    result = subprocess.run(["node", "--input-type=module"], capture_output=True, text=True,
                            input=MODULE.read_text(encoding="utf-8") + "\n" + prelude + checks)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def test_tick_step_picks_smallest_one_two_five_step_with_enough_pixels():
    assert run_js("""console.log(JSON.stringify([
      tickStep(23, 540), tickStep(15, 330), tickStep(15, 329), tickStep(10, 1000), tickStep(10, 440),
      tickStep(1, 100), tickStep(0.3, 1000, 10), tickStep(1000, 300),
    ]));""") == [2, 2, 5, 0.5, 1, 0.5, 0.005, 200]


def test_depth_domain_pads_by_one_and_a_half_percent_of_the_span():
    got = run_js("""console.log(JSON.stringify([
      depthDomain([{depth_m: 10}, {depth_m: 20}], [{depth_m: 12}, {depth_m: 30}]),
      depthDomain([{depth_m: 5}, {depth_m: 5}], [{depth_m: 5}]),
      depthDomain([{depth_m: 0}, {depth_m: 100}]),
    ]));""")
    assert got[0]["min"] == pytest.approx(10 - 0.3) and got[0]["max"] == pytest.approx(30 + 0.3)
    assert got[1] == {"min": 4.5, "max": 5.5}
    assert got[2]["min"] == pytest.approx(-1.5) and got[2]["max"] == pytest.approx(101.5)


def test_nearest_index_returns_row_index_with_ends_and_ties():
    got = run_js("""
    const rows = [{depth_m: 3}, {depth_m: 1}, {depth_m: 2}, {depth_m: 4}];   // acquisition order
    const order = [1, 2, 0, 3];                                               // shallowest first
    console.log(JSON.stringify([
      nearestIndex(order, rows, 0), nearestIndex(order, rows, 99), nearestIndex(order, rows, 2.4),
      nearestIndex(order, rows, 2.6), nearestIndex(order, rows, 2.5), nearestIndex(order, rows, 1.5),
      nearestIndex(order, rows, 3), nearestIndex([0], [{depth_m: 7}], 100),
    ]));""")
    assert got == [1, 3, 2, 0, 2, 1, 0, 0]


GAPS = """
const run = (depths, vals, key = 'v') => {
  const r = depths.map((depth_m, i) => ({depth_m, [key]: vals[i]}));
  const order = r.map((_, i) => i).sort((a, b) => r[a].depth_m - r[b].depth_m);
  return gapRuns(order, r, key);
};
"""


def test_gap_runs_interior_run_is_bounded_halfway_to_neighbours():
    got = run_js(GAPS + "console.log(JSON.stringify(run([1, 2, 4], [1, null, 3])));")
    assert got == [{"from": 1.5, "to": 3, "rows": [1]}]


def test_gap_runs_adjacent_gaps_merge_and_non_finite_values_count():
    got = run_js(GAPS + """console.log(JSON.stringify(run([1, 2, 3, 4, 5], [1, null, undefined, NaN, 5])));""")
    assert got == [{"from": 1.5, "to": 4.5, "rows": [1, 2, 3]}]
    got = run_js(GAPS + """console.log(JSON.stringify(run([1, 2, 3, 4, 5, 6], [1, null, 3, Infinity, 5, 6])));""")
    assert [(g["from"], g["to"], g["rows"]) for g in got] == [(1.5, 2.5, [1]), (3.5, 4.5, [3])]


def test_gap_runs_at_both_ends_extend_by_half_the_end_spacing():
    got = run_js(GAPS + "console.log(JSON.stringify(run([10, 11, 13], [null, 1, null])));")
    assert got == [{"from": 9.5, "to": 10.5, "rows": [0]}, {"from": 12, "to": 14, "rows": [2]}]


def test_gap_runs_unsorted_acquisition_order_reports_row_indices_in_depth_order():
    got = run_js(GAPS + "console.log(JSON.stringify(run([4, 1, 3, 2], [1, 1, null, null])));")
    # depth order is rows 1 (1), 3 (2), 2 (3), 0 (4); the gap covers rows 3 and 2
    assert got == [{"from": 2 - 0.5, "to": 3.5, "rows": [3, 2]}]


def test_gap_runs_zero_is_a_reading_not_a_gap():
    got = run_js(GAPS + "console.log(JSON.stringify([run([1, 2, 3], [0, 0, 0]), run([1, 2, 3], [1, 0, 1])]));")
    assert got == [[], []]


def test_gap_runs_single_row_log_uses_default_half_spacing():
    got = run_js(GAPS + "console.log(JSON.stringify([run([5], [null]), run([5], [1])]));")
    assert got == [[{"from": 4.975, "to": 5.025, "rows": [0]}], []]


def test_gap_runs_whole_log_missing_spans_the_log_plus_half_spacing_each_end():
    got = run_js(GAPS + "console.log(JSON.stringify(run([1, 2, 3], [null, null, null])));")
    assert got == [{"from": 0.5, "to": 3.5, "rows": [0, 1, 2]}]


def test_real_s5_log_has_one_gap_at_sample_zero_and_nearest_depth_lookup():
    raw = server.parse_tfd((server.ROOT / "source" / "S5_UP.tfd").read_bytes(), "S5_UP.tfd")["raw"]
    got = run_js("""
    const rows = DATA;
    const order = rows.map((_, i) => i).sort((a, b) => rows[a].depth_m - rows[b].depth_m);
    const out = {};
    for (const key of ['GR_API', 'K_pct', 'U_ppm', 'Th_ppm']) out[key] = gapRuns(order, rows, key);
    const near = nearestIndex(order, rows, 15.93);
    console.log(JSON.stringify({out, sample: rows[near].sample, near}));""", data=raw)
    runs = got["out"]["GR_API"]
    assert len(runs) == 1
    (run,) = runs
    sample0 = next(i for i, row in enumerate(raw) if row["sample"] == 0)
    assert run["rows"] == [sample0]
    assert run["from"] < 22.916 < run["to"]
    for key in ("K_pct", "U_ppm", "Th_ppm"):
        assert got["out"][key] == []
    assert got["sample"] == 140
