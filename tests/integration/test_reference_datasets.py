"""Validation of the real S5 run, the 301-row synthetic run and the earlier S5 export."""
import csv
import json
from pathlib import Path

import pytest

from drillx.ingest import load_files, set_gr_factor
from drillx.quality_control import validate

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = ROOT / "source" / "examples"
LEGACY = ROOT / "tests" / "fixtures" / "legacy" / "S5_UP_measurements.csv"
ANSWER_KEY = ROOT / "tests" / "fixtures" / "qc_cases" / "six-existing-errors.csv"


@pytest.fixture(scope="module")
def synthetic_report():
    files = [(p.name, p.read_bytes()) for p in sorted(EXAMPLES.glob("SYNTHETIC02_UP_*.csv"))]
    manifest = json.loads((EXAMPLES / "SYNTHETIC02_UP_manifest.json").read_text())
    dataset = load_files(files, gr_factor=manifest["demo_gr_factor"])
    return dataset, validate(dataset)


# Hand-written from six-existing-errors.csv: sample -> (code, field)
SYNTHETIC_EVENTS = {60: ("negative_value", "K_pct"), 100: ("missing_value", "U_ppm"),
                    120: ("gr_mismatch", "GR_API"), 180: ("high_chi2", "chi2"),
                    210: ("high_speed", "speed_m_min"), 240: ("missing_packet", "packet")}


def test_answer_key_matches_expected_samples():
    with ANSWER_KEY.open(encoding="utf-8") as file:
        assert sorted(int(r["sample"]) for r in csv.DictReader(file)) == sorted(SYNTHETIC_EVENTS)


@pytest.mark.parametrize("sample", sorted(SYNTHETIC_EVENTS), ids=lambda s: f"sample_{s}")
def test_synthetic_event_is_flagged(synthetic_report, sample):
    _, report = synthetic_report
    code, field = SYNTHETIC_EVENTS[sample]
    found = [(i["code"], i["field"]) for i in report["issues"] if i["sample"] == sample]
    assert found == [(code, field)]


def test_synthetic_run_has_no_other_issues(synthetic_report):
    _, report = synthetic_report
    assert sorted({i["sample"] for i in report["issues"]}) == sorted(SYNTHETIC_EVENTS)


def test_synthetic_gamma_spike_is_flagged_not_replaced(synthetic_report):
    dataset, report = synthetic_report
    issue = next(i for i in report["issues"] if i["sample"] == 120)
    assert issue["original"] == pytest.approx(779.78745708)
    assert "194.95" in issue["explanation"]
    assert dataset["raw"][120]["GR_API"] == pytest.approx(779.78745708)
    assert sum(s is not None for s in dataset["spectra"]) == 300
    assert sum(s is not None for s in dataset["stabilized"]) == 301
    assert {len(s) for s in dataset["stabilized"]} == {256}


def test_gr_check_is_skipped_without_calibration():
    files = [(p.name, p.read_bytes()) for p in sorted(EXAMPLES.glob("SYNTHETIC02_UP_*.csv"))]
    report = validate(load_files(files))
    assert report["checks"]["gr_consistency"]["status"] == "skipped"
    assert not [i for i in report["issues"] if i["code"] == "gr_mismatch"]


def test_s5_tfd_validation(s5_dataset):
    report = validate(s5_dataset)
    assert report["checks"]["gr_consistency"] == {**report["checks"]["gr_consistency"], "status": "run",
                                                  "factor": 0.599799}
    assert [(i["code"], i["sample"], i["field"]) for i in report["issues"]] == [("missing_packet", 0, "packet")]
    assert len(s5_dataset["raw"]) == 460
    assert sum(s is not None for s in s5_dataset["spectra"]) == 459
    assert {len(s) for s in s5_dataset["spectra"] if s} == {512}
    assert {len(s) for s in s5_dataset["stabilized"]} == {300}
    peak = max(s5_dataset["raw"], key=lambda r: r["U_ppm"])
    assert peak["U_ppm"] == pytest.approx(161.0426, abs=1e-3)
    assert peak["depth_m"] == pytest.approx(15.984, abs=1e-3)


def test_tfd_header_calibration_cannot_be_overridden(s5_dataset):
    from drillx.errors import DataError
    with pytest.raises(DataError):
        set_gr_factor(s5_dataset, 0.5)


def test_legacy_export_aliases_and_frame_mapping():
    dataset = load_files([(LEGACY.name, LEGACY.read_bytes())], gr_factor=0.599799)
    raw = dataset["raw"]
    assert len(raw) == 460
    assert [r["sample"] for r in raw] == list(range(460))
    assert dataset["input"]["source_ids"] == list(range(1, 461))
    assert dataset["metadata"]["id_mapping"]["offset"] == -1
    assert sum(r["GR_API"] is not None for r in raw) == 459
    assert raw[0]["GR_API"] is None
    assert raw[1]["GR_API"] == pytest.approx(104.9755642443514)  # GR_API_estimated, not GR_cps 175.0
    assert raw[1]["timestamp"] == "2026-03-25 15:26:03.390"
    assert raw[1]["chi2"] == pytest.approx(0.48203009366989136)
    assert raw[1]["K_pct_err"] == pytest.approx(0.952487760772705)
    # Frame 1 has a blank GR_API_estimated and no packet (its -999 is in GR_stored,
    # which is not a GR_API alias): one packet gap, same as the native TFD.
    report = validate(dataset)
    assert [(i["code"], i["sample"], i["field"]) for i in report["issues"]] == [("missing_packet", 0, "packet")]


def test_legacy_export_matches_tfd(s5_dataset):
    legacy = load_files([(LEGACY.name, LEGACY.read_bytes())])["raw"]
    assert len(legacy) == len(s5_dataset["raw"])
    for new, old in zip(legacy, s5_dataset["raw"]):
        assert new["sample"] == old["sample"]
        for field in ("depth_m", "K_pct", "U_ppm", "Th_ppm", "GR_API", "counts"):
            if old[field] is None:
                assert new[field] is None, (old["sample"], field)
            else:
                assert new[field] == pytest.approx(old[field], rel=1e-6, abs=1e-9), (old["sample"], field)


@pytest.mark.parametrize("content, column", [
    (b"sample,frame_id,depth_m,K_pct\n0,1,1,1\n1,3,0.9,1\n", "frame_id"),
    (b"sample,frame_id,depth_m,K_pct\n0,5,1,1\n", "frame_id"),
    (b"frame_id,depth_m,K_pct\n1,1,1\n1,0.9,1\n", "frame_id"),
    (b"sample,depth_m,GR_API,GR_API_candidate\n0,1,10,12\n", "GR_API_candidate"),
], ids=["inconsistent_offset", "offset_too_large", "duplicate_frame", "conflicting_aliases"])
def test_conflicting_identifiers_are_rejected(content, column):
    from drillx.errors import DataError
    from drillx.readers import parse_csv
    with pytest.raises(DataError) as error:
        parse_csv(content, "conflict.csv")
    assert error.value.field == column and error.value.row is not None
