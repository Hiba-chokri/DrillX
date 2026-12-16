"""exportSpectrum and paintHeatmap from static/js/log-view.js: what the PNG and PDF exports show, run through Node."""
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


def export(spectra, stabilized):
    return run_js(f"console.log(JSON.stringify(exportSpectrum({{spectra: {json.dumps(spectra)}, "
                  f"stabilized: {json.dumps(stabilized)}}})));")


@needs_node
def test_raw_spectra_win_when_every_sample_has_one():
    got = export([[1, 2], [3, 4]], [[9, 9], [9, 9]])
    assert got["kind"] == "spectra" and got["values"] == [[1, 2], [3, 4]]
    assert (got["available"], got["total"]) == (2, 2)
    assert got["title"] == "Original raw spectrum" and got["note"] == ""


@needs_node
def test_raw_gaps_are_reported_as_missing_not_as_zero_counts():
    got = export([[1, 2], None, [], [5, 6]], [[9, 9]] * 4)
    assert got["kind"] == "spectra" and got["available"] == 2 and got["total"] == 4
    assert "2 of 4 samples have no raw spectrum" in got["note"] and "not zero counts" in got["note"]
    assert "stabilized" not in got["title"].lower()


@needs_node
def test_single_gap_uses_singular_wording():
    got = export([[1]] * 459 + [None], [])
    assert "1 of 460 samples has no raw spectrum" in got["note"]


@needs_node
def test_stabilized_is_used_only_when_there_is_no_raw_spectrum():
    got = export([None, []], [[1, 2], [3, 4]])
    assert got["kind"] == "stabilized" and got["values"] == [[1, 2], [3, 4]]
    assert got["title"] == "Original stabilized spectrum"
    assert got["note"].startswith("This run has no raw spectra.")


@needs_node
def test_stabilized_gaps_are_reported():
    got = export([None] * 5, [[1], None, None, [2], None])
    assert got["kind"] == "stabilized" and (got["available"], got["total"]) == (2, 5)
    assert "3 of 5 samples have no stabilized spectrum" in got["note"] and "not zero counts" in got["note"]
    assert got["note"].startswith("This run has no raw spectra.")


@needs_node
@pytest.mark.parametrize("spectra, stabilized", [
    ([None, None], [None, None]), ([[], []], [[], []]), ([], []),
])
def test_no_spectra_at_all_says_so_and_never_mentions_stabilized_in_the_title(spectra, stabilized):
    got = export(spectra, stabilized)
    assert got["kind"] is None and got["values"] is None and got["available"] == 0
    assert got["title"] == "Spectral data not available"
    assert "stabilized" not in got["title"].lower()
    assert "no raw or stabilized spectra" in got["note"]


@needs_node
def test_all_zero_spectrum_is_a_real_spectrum():
    got = export([[0, 0, 0], None], [])
    assert got["kind"] == "spectra" and got["available"] == 1 and got["values"][0] == [0, 0, 0]
    got = export([], [[0, 0], [0, 0]])
    assert got["kind"] == "stabilized" and got["available"] == 2 and got["note"].startswith("This run has no raw")


def _body(name):
    return re.search(r"(?:async )?function " + name + r"\([^)]*\) \{\n(.*?)\n\}\n", APP, re.S)[1]


@pytest.mark.parametrize("name", ["pngExport", "preparePrint"])
def test_png_and_print_take_title_note_and_image_from_the_same_choice(name):
    body = _body(name)
    assert "exportHeatmap()" in body
    # the image is optional, the title and the explanation are not written by hand
    assert "heat.canvas" in body and "heat.title" in body and "heat.note" in body
    assert "stabilized spectrum'" not in body and "'stabilized'} spectrum" not in body


def test_export_heatmap_draws_nothing_when_the_run_has_no_spectra():
    body = _body("exportHeatmap")
    assert "exportSpectrum(state.data)" in body and "paintHeatmap(" in body
    assert body.index("canvas:null") < body.index("createElement('canvas')")


def test_old_silent_stabilized_fallback_is_gone():
    assert "?'spectra':'stabilized';drawHeatmap" not in APP


# --- paintHeatmap -------------------------------------------------------------------------------------------

FAKE_CTX = """
const ZERO = /^(rgba?\\(\\s*22\\s*,\\s*44\\s*,\\s*57\\b|#162c39$)/i;
function paint(values, rows, order, bounds, W = 200, H = 100) {
  const rects = []; let fill = '#000';
  const ctx = {
    set fillStyle(v) { fill = String(v); }, get fillStyle() { return fill; },
    fillRect(x, y, w, h) { rects.push({x, y, w, h, fill, zero: ZERO.test(fill.trim())}); },
    beginPath() {}, moveTo() {}, lineTo() {}, stroke() {}, save() {}, restore() {}, rect() {}, clip() {},
    strokeStyle: '', lineWidth: 1, globalAlpha: 1,
  };
  paintHeatmap(ctx, W, H, {values, rows, order, bounds});
  return rects;
}
const rows = [10, 20, 30].map(depth_m => ({depth_m}));
const order = [0, 1, 2];
const spec = v => Array(8).fill(v);
"""


def paint(checks):
    return run_js(FAKE_CTX + checks)


@needs_node
def test_heatmap_zero_colour_is_never_painted_for_background_or_missing_samples():
    # rows at depth 10, 20, 30 over bounds 0..40 on a 100 px canvas; the middle sample is missing
    got = paint("""
    const rects = paint([spec(5), null, spec(9)], rows, order, {min: 0, max: 40});
    console.log(JSON.stringify({zero: rects.filter(r => r.zero), painted: rects.length,
      data: rects.filter(r => !r.zero).length}));""")
    assert got["zero"] == [], "zero colour painted over background or a missing sample"
    assert got["data"] > 0


@needs_node
def test_heatmap_recorded_all_zero_sample_is_painted_in_the_zero_colour_only_within_its_own_band():
    got = paint("""
    const rects = paint([spec(0), null, spec(9)], rows, order, {min: 0, max: 40});
    console.log(JSON.stringify({zero: rects.filter(r => r.zero), data: rects.filter(r => !r.zero).length}));""")
    assert got["zero"], "a recorded all-zero sample must be drawn in the zero colour"
    # sample 0 is at depth 10 (y = 25); the missing sample at 20 starts halfway (y = 37.5): nothing zero below that
    assert all(r["y"] + r["h"] <= 37.5 + 1.01 for r in got["zero"]), got["zero"]
    assert got["data"] > 0


@needs_node
def test_heatmap_does_not_paint_zero_colour_outside_the_recorded_depths():
    got = paint("""
    const rects = paint([spec(0), spec(0), spec(0)], rows, order, {min: 0, max: 100}, 200, 100);
    console.log(JSON.stringify(rects.filter(r => r.zero)));""")
    assert got, "recorded zero samples must be painted"
    # recorded depths 10..30 occupy y = 10..30 (plus at most half a sample spacing, 5 px, at either end)
    assert min(r["y"] for r in got) >= 5 - 1.01
    assert max(r["y"] + r["h"] for r in got) <= 35 + 1.01


@needs_node
def test_heatmap_with_no_samples_at_all_paints_no_zero_colour():
    got = paint("""
    const rects = paint([null, null, null], rows, order, {min: 0, max: 40});
    console.log(JSON.stringify(rects.filter(r => r.zero)));""")
    assert got == []


@needs_node
def test_heatmap_accepts_acquisition_order_that_differs_from_depth_order():
    got = paint("""
    const r2 = [{depth_m: 30}, {depth_m: 10}, {depth_m: 20}];
    const rects = paint([spec(9), spec(0), null], r2, [1, 2, 0], {min: 0, max: 40});
    console.log(JSON.stringify(rects.filter(r => r.zero)));""")
    assert got and all(r["y"] + r["h"] <= 37.5 + 1.01 for r in got)


@needs_node
def test_scattered_gaps_keep_their_true_height_and_do_not_hide_recorded_neighbours():
    # 300 samples, every 10th missing: the white bands must cover about 10 % of the log, not more
    got = paint("""
    const many = Array.from({length: 300}, (_, i) => ({depth_m: i * 0.05}));
    const values = many.map((_, i) => i % 10 === 5 ? null : spec(4));
    const rects = paint(values, many, many.map((_, i) => i), {min: 0, max: 15}, 1400, 420);
    const white = rects.filter(r => r.fill.toLowerCase() === '#ffffff');
    console.log(JSON.stringify({count: white.length, covered: white.reduce((sum, r) => sum + r.h, 0)}));""")
    assert got["count"] == 30
    assert got["covered"] == pytest.approx(42, rel=0.05)


def test_png_draws_the_heat_map_only_when_there_is_one():
    assert re.search(r"if\(heat\.canvas\)\{\n\s*ctx\.drawImage\(heat\.canvas", _body("pngExport"))
    assert "${heat.canvas?`" in _body("preparePrint")
