"""Testing mode on real S5 CSV headers, legacy frame_id files and unsupported requests."""
import csv
import io
from pathlib import Path

import pytest

from drillx.fault_injection import ERROR_TYPES, inject, run_trial
from drillx.ingest import load_files

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "source"
LEGACY = ROOT / "tests" / "fixtures" / "legacy" / "S5_UP_measurements.csv"
DEFAULT_TYPES = ["spike", "text_value", "time_reversal", "frozen_signal"]


def s5_files():
    return [(p.name, p.read_bytes()) for p in sorted(SOURCE.glob("S5*.csv"))]


def _table(files, name):
    data = dict(files)[name].decode()
    return list(csv.DictReader(io.StringIO(data)))


def test_default_types_on_s5_csv_create_every_requested_type():
    result = run_trial(s5_files(), DEFAULT_TYPES, 0.02, 42, 0.599799)
    report = result["report"]
    assert report["rejected"] is False
    assert {e["type"] for e in result["answer_key"]} == set(DEFAULT_TYPES)
    assert report["assessable"] is True and report["recall"] == 1.0, report["missed"]
    for kind in DEFAULT_TYPES:
        assert report["by_type"][kind]["requested"] > 0
        assert report["by_type"][kind]["injected"] == report["by_type"][kind]["requested"]


def test_s5_gamma_spike_changes_api_cells_only():
    files = s5_files()
    result = inject(files, ["spike"], rate=0.02, seed=42, gr_factor=0.599799)
    events = result["answer_key"]
    assert len(events) == round(0.02 * 460)
    before = _table(files, "S5_measurements.csv")
    after = _table(result["files"], "S5_measurements.csv")
    for event in events:
        assert event["column"] == "GR_API_candidate" and event["field"] == "GR_API"
        old, new = before[event["sample"]], after[event["sample"]]
        assert float(new["GR_API_candidate"]) == pytest.approx(4 * float(old["GR_API_candidate"]))
        for column in ("counts", "live_s", "live_ticks", "GR_stored"):
            assert new[column] == old[column]
    changed = [i for i, (a, b) in enumerate(zip(before, after)) if a != b]
    assert sorted(changed) == sorted(e["sample"] for e in events)


def test_s5_gamma_spike_is_detected_independently():
    result = run_trial(s5_files(), ["spike"], 0.02, 42, 0.599799)
    report = result["report"]
    assert report["recall"] == 1.0 and report["missed"] == []
    assert all(i["code"] == "gr_mismatch" for i in report["matched_issues"])


def test_spike_without_calibration_is_reported_as_untestable():
    result = run_trial(s5_files(), ["spike"], 0.02, 42, None)
    report = result["report"]
    assert result["answer_key"] == []
    assert report["assessable"] is False
    assert report["precision"] is None and report["recall"] is None and report["f1"] is None
    assert "calibration" in report["by_type"]["spike"]["reason"]


def test_legacy_frame_id_file_is_supported():
    files = [(LEGACY.name, LEGACY.read_bytes())]
    result = run_trial(files, ["text_value", "spike", "negative_value"], 0.02, 3, 0.599799)
    assert result["report"]["recall"] == 1.0
    for event in result["answer_key"]:
        assert event["row"] == event["sample"] + 2
        assert event["source_id"] == event["sample"] + 1


def test_unsupported_types_explain_what_could_not_be_tested():
    files = [("m.csv", b"sample,depth_m,K_pct\n" + b"\n".join(f"{i},{10 - i * .05:.2f},{1 + i % 3}".encode()
                                                              for i in range(40)))]
    result = run_trial(files, ["spike", "time_reversal", "spectrum_mismatch", "invalid_counts"], 0.05, 1, None)
    by_type = result["report"]["by_type"]
    assert result["answer_key"] == [] and result["report"]["assessable"] is False
    assert "GR" in by_type["spike"]["reason"]
    assert "timestamp" in by_type["time_reversal"]["reason"]
    assert "raw spectrum" in by_type["spectrum_mismatch"]["reason"]
    assert "counts" in by_type["invalid_counts"]["reason"]


def test_delimiters_and_aliases_from_the_reader_are_respected():
    lines = ["sample;depth_m;K_converted;U_converted;Th_converted"]
    lines += [f"{i};{10 - i * .05:.2f};{1 + i * .01:.3f};{2 + i * .01:.3f};{3 + i * .01:.3f}" for i in range(60)]
    files = [("semi.csv", "\n".join(lines).encode())]
    result = run_trial(files, ["text_value", "negative_value"], 0.05, 9, None)
    assert result["report"]["recall"] == 1.0
    assert {e["column"] for e in result["answer_key"]} <= {"K_converted", "U_converted", "Th_converted"}
    assert dict(result["files"])["semi.csv"].decode().splitlines()[0] == lines[0]


def test_duplicate_id_rejection_is_separate_from_row_events():
    result = run_trial(s5_files(), ["duplicate_id", "text_value"], 0.02, 5, 0.599799)
    report = result["report"]
    assert report["rejected"] is True and report["expected_rejection"] is True
    assert report["rejection"]["field"] == "sample"
    assert report["assessable"] is False and report["recall"] is None
    assert report["by_type"]["text_value"]["status"] == "not_assessed"


@pytest.mark.parametrize("kind", sorted(ERROR_TYPES))
def test_every_type_runs_on_s5_without_server_error(kind):
    result = run_trial(s5_files(), [kind], 0.02, 42, 0.599799)
    assert result["report"]["by_type"][kind]["requested"] >= 1


def test_s5_trial_files_are_copies():
    files = s5_files()
    snapshot = [bytes(d) for _, d in files]
    run_trial(files, DEFAULT_TYPES, 0.02, 42, 0.599799)
    assert [d for _, d in files] == snapshot
    assert [(p.name, p.read_bytes()) for p in sorted(SOURCE.glob("S5*.csv"))] == files
    load_files(files)  # originals still load
