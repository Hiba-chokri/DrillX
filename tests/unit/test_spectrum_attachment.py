"""Attaching spectra merges by sample ID and original depth, and never loses stored data."""
import copy
from pathlib import Path

import pytest

from drillx.errors import DataError
from drillx.readers import attach_spectra, parse_csv

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "source" / "S5_raw_spectrum.csv"
STABILIZED = ROOT / "source" / "S5_stabilized_spectrum.csv"


def _lines(path, count):
    return b"\n".join(path.read_bytes().splitlines()[:count + 1])


def _row(path, sample):
    lines = path.read_bytes().splitlines()
    return lines[0], next(line for line in lines[1:] if line.split(b",")[0] == str(sample).encode())


@pytest.mark.parametrize("path, key", [(RAW, "spectra"), (STABILIZED, "stabilized")], ids=["raw", "stabilized"])
def test_partial_attachment_merges_and_keeps_other_samples(s5_dataset, path, key):
    before = copy.deepcopy(s5_dataset)
    count = attach_spectra(s5_dataset, _lines(path, 1), "partial.csv")
    assert count == 1
    assert s5_dataset[key] == before[key]  # identical values merged; nothing lost
    assert s5_dataset["raw"] == before["raw"]
    assert s5_dataset["metadata"]["attachments"][-1] == "partial.csv"


def test_partial_attachment_adds_new_spectrum_without_touching_others():
    data = parse_csv((ROOT / "source" / "S5_measurements.csv").read_bytes(), "S5_measurements.csv")
    attach_spectra(data, RAW.read_bytes(), "raw.csv")
    full = copy.deepcopy(data["spectra"])
    data["spectra"][5] = None  # simulate a sample that has no spectrum yet
    header, line = _row(RAW, 5)
    attach_spectra(data, header + b"\n" + line, "one.csv")
    assert data["spectra"] == full


def test_conflicting_values_are_rejected_and_state_is_unchanged(s5_dataset):
    header, line = _row(RAW, 3)
    cells = line.split(b",")
    cells[10] = str(int(cells[10]) + 7).encode()
    before = copy.deepcopy(s5_dataset)
    with pytest.raises(DataError) as error:
        attach_spectra(s5_dataset, header + b"\n" + b",".join(cells), "conflict.csv")
    assert error.value.row == 2 and error.value.field == "sample"
    assert "already has a different" in str(error.value)
    assert s5_dataset == before


def test_failure_late_in_file_leaves_previous_state_intact(s5_dataset):
    lines = RAW.read_bytes().splitlines()
    bad = lines[5].split(b",")
    bad[7] = b"-1"
    content = b"\n".join([lines[0], *lines[1:5], b",".join(bad)])
    before = copy.deepcopy(s5_dataset)
    with pytest.raises(DataError) as error:
        attach_spectra(s5_dataset, content, "late_error.csv")
    assert error.value.row == 6
    assert s5_dataset == before


def test_duplicate_ids_are_rejected_without_change(s5_dataset):
    header, line = _row(RAW, 4)
    before = copy.deepcopy(s5_dataset)
    with pytest.raises(DataError, match="duplicated"):
        attach_spectra(s5_dataset, b"\n".join([header, line, line]), "dup.csv")
    assert s5_dataset == before


def test_blank_rows_keep_an_existing_spectrum(s5_dataset):
    header, line = _row(RAW, 7)
    cells = line.split(b",")
    blank = b",".join(cells[:2] + [b""] * (len(cells) - 2))
    before = copy.deepcopy(s5_dataset["spectra"])
    with pytest.raises(DataError, match="no available spectra"):
        attach_spectra(s5_dataset, header + b"\n" + blank, "blank.csv")
    assert s5_dataset["spectra"] == before


def test_channel_count_must_match_existing_spectra(s5_dataset):
    before = copy.deepcopy(s5_dataset)
    with pytest.raises(DataError, match="channels"):
        attach_spectra(s5_dataset, b"sample,depth_m,ch_0,ch_1\n3,22.766680717468262,1,2\n", "short.csv")
    assert s5_dataset == before


def test_wrong_depth_is_rejected_without_change(s5_dataset):
    header, line = _row(RAW, 9)
    cells = line.split(b",")
    cells[1] = b"1.0"
    before = copy.deepcopy(s5_dataset)
    with pytest.raises(DataError) as error:
        attach_spectra(s5_dataset, header + b"\n" + b",".join(cells), "depth.csv")
    assert error.value.field == "depth_m"
    assert s5_dataset == before
