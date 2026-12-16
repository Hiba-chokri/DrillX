"""The Hampel filter only proposes; replacements require explicit approval."""
import copy
import csv
from pathlib import Path

import pytest

from drillx.corrections import REASON_ZERO_MAD, preview, process, run
from drillx.errors import DataError
from drillx.readers.common import CURVES

REVIEW = Path(__file__).resolve().parents[1] / "fixtures" / "legacy" / "S5-filter-review.csv"


def _curves(rows):
    return [{f: r[f] for f in CURVES} for r in rows]


def test_s5_preview_matches_every_reviewed_cell(s5_dataset):
    with REVIEW.open(encoding="utf-8") as file:
        review_rows = list(csv.DictReader(file))
    suggestions = preview(s5_dataset)
    assert len(suggestions) == len(review_rows) == 219
    actual = {(s["sample"], s["field"]): s for s in suggestions}
    for expected in review_rows:
        cell = actual[(int(expected["sample"]), expected["field"])]
        assert cell["original"] == pytest.approx(float(expected["original"]), rel=1e-12)
        assert cell["suggested"] == pytest.approx(float(expected["Hampel_preview"]), rel=1e-12, abs=1e-12)
        assert cell["local_mad"] == pytest.approx(float(expected["local_MAD"]), rel=1e-12, abs=1e-12)
        assert cell["reason"] == expected["reason"]
    assert len({s["sample"] for s in suggestions}) == 184


def test_zero_mad_suggestions_are_review_only(s5_dataset):
    zero = [s for s in preview(s5_dataset) if s["local_mad"] == 0]
    assert len(zero) == 137
    assert all(not s["eligible"] and s["reason"] == REASON_ZERO_MAD for s in zero)
    with pytest.raises(DataError, match="review-only"):
        process(s5_dataset, {"despike": True}, [], [{"sample": zero[0]["sample"], "field": zero[0]["field"]}])


def test_despike_without_approval_changes_nothing(s5_dataset):
    rows, _, _ = process(s5_dataset, {"despike": True})
    assert _curves(rows) == _curves(s5_dataset["raw"])


def test_s5_peaks_survive_preview(s5_dataset):
    before = copy.deepcopy(s5_dataset)
    preview(s5_dataset)
    rows, _, _ = process(s5_dataset, {"despike": True})
    assert s5_dataset == before
    assert rows[133]["Th_ppm"] == pytest.approx(53.10828969268799)
    assert max(r["U_ppm"] for r in rows) == pytest.approx(161.0426337890625)


def test_approved_spike_is_applied_and_recorded(s5_dataset):
    target = next(s for s in preview(s5_dataset) if s["eligible"])
    rows, _, _, extra = run(s5_dataset, {"despike": True}, [], [{"sample": target["sample"], "field": target["field"]}])
    index = target["index"]
    assert rows[index][target["field"]] == target["suggested"]
    assert rows[index]["status"][target["field"]] == "corrected"
    assert rows[index]["despiked"] is True
    assert extra["changes"] == [{"sample": target["sample"], "depth_m": s5_dataset["raw"][index]["depth_m"],
                                 "field": target["field"], "original": target["original"],
                                 "value": target["suggested"], "kind": "spike_approved"}]


@pytest.mark.parametrize("approval", [
    [{"sample": 9999, "field": "U_ppm"}], [{"sample": 1, "field": "depth_m"}], ["bad"], "bad",
], ids=["unknown_sample", "unknown_field", "not_object", "not_list"])
def test_invalid_approvals_are_rejected(s5_dataset, approval):
    with pytest.raises(DataError):
        process(s5_dataset, {}, [], approval)


def test_duplicate_approval_is_rejected(s5_dataset):
    target = next(s for s in preview(s5_dataset) if s["eligible"])
    approval = {"sample": target["sample"], "field": target["field"]}
    with pytest.raises(DataError):
        process(s5_dataset, {}, [], [approval, dict(approval)])
