"""Manual edits are final, gaps survive smoothing, reset recovers the original."""
import copy

import pytest

from drillx.corrections import apply, preview, process
from drillx.errors import DataError
from drillx.ingest import load_files
from drillx.readers.common import CURVES


def _curves(rows):
    return [{f: r[f] for f in CURVES} for r in rows]


def test_manual_edit_is_final_under_despike_and_smoothing(synthetic_dataset):
    edit = [{"sample": 60, "field": "K_pct", "value": 2.452776, "reason": "Reference value"}]
    suggestions = preview(synthetic_dataset, {}, edit)
    assert not [s for s in suggestions if (s["sample"], s["field"]) == (60, "K_pct")]
    approvals = [{"sample": s["sample"], "field": s["field"]} for s in suggestions if s["eligible"]]
    rows, _, _ = process(synthetic_dataset, {"despike": True, "smooth_m": 0.25}, edit, approvals)
    assert rows[60]["K_pct"] == 2.452776
    assert rows[60]["status"]["K_pct"] == "approved"
    assert rows[60]["manual_fields"] == ["K_pct"]
    assert "Negative K_pct" in rows[60]["original_flags"]


def test_smoothing_keeps_unedited_gaps(synthetic_dataset):
    rows, _, _ = process(synthetic_dataset, {"smooth_m": 0.5})
    assert rows[100]["U_ppm"] is None
    assert rows[100]["status"]["U_ppm"] == "missing"
    assert rows[240]["GR_API"] is None


def test_statuses_distinguish_missing_invalid_suspicious():
    data = load_files([("m.csv", b"sample,depth_m,K_pct,U_ppm,Th_ppm\n0,2,1,abc,-1\n1,1.95,1,,2\n")])
    rows, _, _ = process(data)
    assert rows[0]["status"] == {"GR_API": "missing", "K_pct": "ok", "U_ppm": "invalid", "Th_ppm": "suspicious"}
    assert rows[1]["status"]["U_ppm"] == "missing"


def test_reset_recovers_original_and_keeps_history(synthetic_dataset):
    target = next(s for s in preview(synthetic_dataset) if s["eligible"])
    apply(synthetic_dataset, {"despike": True, "smooth_m": 0.25, "depth_shift": 0.1},
          [{"sample": 60, "field": "K_pct", "value": 2.45, "reason": "check"}],
          [{"sample": target["sample"], "field": target["field"]}])
    assert synthetic_dataset["changes"]
    apply(synthetic_dataset, {}, [], [])
    assert _curves(synthetic_dataset["processed"]) == _curves(synthetic_dataset["raw"])
    assert [r["depth_m"] for r in synthetic_dataset["processed"]] == [r["depth_m"] for r in synthetic_dataset["raw"]]
    assert synthetic_dataset["changes"] == [] and len(synthetic_dataset["history"]) == 2
    assert synthetic_dataset["history"][0]["approvals"][0]["sample"] == target["sample"]


def test_spectra_are_never_altered(synthetic_dataset):
    spectra = copy.deepcopy(synthetic_dataset["spectra"])
    stabilized = copy.deepcopy(synthetic_dataset["stabilized"])
    apply(synthetic_dataset, {"smooth_m": 1, "depth_shift": 0.3, "despike": True})
    assert synthetic_dataset["spectra"] == spectra and synthetic_dataset["stabilized"] == stabilized


@pytest.mark.parametrize("options", [{"flat_run_min": 2}, {"flat_run_min": 7.5}, {"flat_run_min": "x"}],
                         ids=["too_small", "fractional", "text"])
def test_flat_run_option_is_validated(synthetic_dataset, options):
    with pytest.raises(DataError):
        process(synthetic_dataset, options)
