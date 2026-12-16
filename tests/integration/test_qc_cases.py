"""Acceptance tests for the 27 QC folders (desired column of test-results.csv).

Expected outcomes are written by hand here. They do not come from production
code. Each folder runs as its own test, for example:
    python -m pytest "tests/integration/test_qc_cases.py::test_qc_case[13_depth_repeat]"
"""
import csv
from pathlib import Path

import pytest

from drillx.errors import DataError
from drillx.ingest import load_files
from drillx.quality_control import validate

CASES = Path(__file__).resolve().parents[1] / "fixtures" / "qc_cases"
DEMO_GR_FACTOR = 0.599799  # stated in the QC README; supplied explicitly for CSVs

# (code, sample, field, disposition[, original token])
ACCEPTED = {
    "00_control": [],
    "01_GR_spike": [("gr_mismatch", 6, "GR_API", "review")],
    "02_missing_U": [("missing_value", 6, "U_ppm", "keep_gap", "")],
    "03_U_text": [("invalid_text", 6, "U_ppm", "keep_gap", "abc")],
    "04_K_negative": [("negative_value", 6, "K_pct", "review")],
    "05_chi2_high": [("high_chi2", 6, "chi2", "review")],
    "06_speed_high": [("high_speed", 6, "speed_m_min", "review")],
    "07_chi2_text": [("invalid_text", 6, "chi2", "keep_gap", "abc")],
    "08_counts_negative": [("invalid_counts", 6, "counts", "quarantine")],
    "09_counts_fraction": [("invalid_counts", 6, "counts", "quarantine")],
    "10_live_zero": [("non_positive_live_time", 6, "live_s", "quarantine")],
    "11_dead_negative": [("negative_dead_time", 6, "dead_s", "quarantine")],
    "13_depth_repeat": [("repeated_depth", 6, "depth_m", "review")],
    "14_depth_reversal": [("direction_change", 6, "depth_m", "review")],
    "15_time_reverse": [("time_not_increasing", 6, "timestamp", "review")],
    "16_time_text": [("invalid_timestamp", 6, "timestamp", "excluded_from_replay", "unknown")],
    "17_no_Th_column": [("absent_column", None, "Th_ppm", "notice")],
    "19_error_negative": [("negative_uncertainty", 6, "U_ppm_err", "review")],
    "20_flat_signal": [("flat_run", 2, "U_ppm", "review")],
    "21_sentinel": [("missing_sentinel", 6, "GR_API", "keep_gap", "-999.00")],
    "22_missing_packet": [("missing_packet", 6, "packet", "keep_gap")],
    "23_total_mismatch": [("spectrum_count_mismatch", 6, "raw_spectrum", "review")],
}

# Structurally unusable input: (stage, file row, column named in the error)
REJECTED = {
    "12_sample_reused": ("measurements", 8, "sample"),
    "18_depth_text": ("measurements", 8, "depth_m"),
    "24_wrong_depth": ("raw_spectrum", 8, "depth_m"),
    "25_fractional_channel": ("raw_spectrum", 8, "ch_33"),
    "26_negative_channel": ("raw_spectrum", 8, "ch_33"),
}

ALL_FOLDERS = sorted(p.name for p in CASES.iterdir() if p.is_dir())


def _files(folder):
    return [(path.name, path.read_bytes()) for path in sorted((CASES / folder).glob("*.csv"))]


def test_every_folder_has_exactly_one_expectation():
    assert len(ALL_FOLDERS) == 27
    assert sorted([*ACCEPTED, *REJECTED]) == ALL_FOLDERS
    with (CASES / "test-results.csv").open(encoding="utf-8") as file:
        assert [row["folder"] for row in csv.DictReader(file)] == ALL_FOLDERS


@pytest.mark.qc_case
@pytest.mark.parametrize("folder", ALL_FOLDERS, ids=ALL_FOLDERS)
def test_qc_case(folder):
    if folder in REJECTED:
        stage, row, column = REJECTED[folder]
        with pytest.raises(DataError) as error:
            load_files(_files(folder), gr_factor=DEMO_GR_FACTOR)
        assert error.value.row == row
        assert error.value.field == column
        assert f"Row {row}" in str(error.value) and column in str(error.value)
        assert error.value.stage == stage
        return
    dataset = load_files(_files(folder), gr_factor=DEMO_GR_FACTOR)
    report = validate(dataset)
    actual = [(i["code"], i["sample"], i["field"], i["disposition"]) for i in report["issues"]]
    expected = [entry[:4] for entry in ACCEPTED[folder]]
    assert actual == expected
    for issue, entry in zip(report["issues"], ACCEPTED[folder]):
        if len(entry) == 5:
            assert issue["original"] == entry[4]
        assert issue["explanation"] and issue["action"] and issue["severity"]
        if issue["sample"] is not None:
            assert issue["depth_m"] == dataset["raw"][issue["sample"]]["depth_m"]
            assert issue["row"] == issue["sample"] + 2
    # Accepted files keep every record in acquisition order.
    assert [r["sample"] for r in dataset["raw"]] == list(range(13))
