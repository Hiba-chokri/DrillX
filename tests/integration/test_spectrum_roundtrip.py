"""Export after a depth shift, then reimport measurements with both spectrum CSVs."""
import copy

import pytest

from drillx.corrections import apply
from drillx.errors import DataError
from drillx.exports import spectrum_csv, table_csv
from drillx.ingest import load_files


def _export(dataset, shift):
    dataset = copy.deepcopy(dataset)
    apply(dataset, {"depth_shift": shift})
    return dataset, [("corrected_measurements.csv", table_csv(dataset["processed"])),
                     ("raw_spectra.csv", spectrum_csv(dataset, "spectra")),
                     ("stabilized_spectra.csv", spectrum_csv(dataset, "stabilized"))]


@pytest.mark.parametrize("name", ["s5_dataset", "synthetic_dataset"])
@pytest.mark.parametrize("shift", [0.1, 0.0], ids=["shift_plus_0.10", "original_depth"])
def test_reimport_after_depth_shift(request, name, shift):
    source = request.getfixturevalue(name)
    exported, files = _export(source, shift)
    again = load_files(files)
    assert [r["sample"] for r in again["raw"]] == [r["sample"] for r in source["raw"]]
    for new, processed, raw in zip(again["raw"], exported["processed"], source["raw"]):
        assert new["depth_m"] == pytest.approx(processed["depth_m"], abs=1e-12)
        assert new["depth_m"] == pytest.approx(raw["depth_m"] + shift, abs=1e-9)
    assert again["input"]["original_depths"] == pytest.approx([r["depth_m"] for r in source["raw"]], abs=1e-12)
    assert again["spectra"] == source["spectra"]
    for new, old in zip(again["stabilized"], source["stabilized"]):
        assert (new is None) == (old is None)
        if old is not None:
            assert new == pytest.approx(old, rel=1e-12, abs=0)
    missing = [i for i, s in enumerate(source["spectra"]) if s is None]
    assert [i for i, s in enumerate(again["spectra"]) if s is None] == missing


def test_spectrum_from_another_run_is_rejected(synthetic_dataset):
    _, files = _export(synthetic_dataset, 0.1)
    measurements, raw_spectra = files[0], files[1][1].decode().splitlines()
    header, first = raw_spectra[0], raw_spectra[1].split(",")
    first[1] = str(float(first[1]) + 0.5)  # a different acquisition depth
    with pytest.raises(DataError) as error:
        load_files([measurements, ("other.csv", "\n".join([header, ",".join(first)]).encode())])
    assert error.value.field == "depth_m" and error.value.row == 2


def test_shifted_depth_is_not_a_spectrum_join_key(synthetic_dataset):
    exported, files = _export(synthetic_dataset, 0.1)
    lines = files[1][1].decode().splitlines()
    header = lines[0].split(",")
    assert header[:3] == ["sample", "depth_m", "corrected_depth_m"]
    shifted = [line.split(",") for line in lines[1:]]
    for row in shifted:
        row[1] = row[2]  # someone replaced acquisition depth by the shifted depth
    with pytest.raises(DataError):
        load_files([files[0], ("shifted.csv", "\n".join([",".join(header), *[",".join(r) for r in shifted]]).encode())])


def test_measurement_export_has_both_depths_and_new_columns_last(synthetic_dataset):
    exported, files = _export(synthetic_dataset, 0.1)
    header = files[0][1].decode().splitlines()[0].split(",")
    old = ["sample", "depth_m", "raw_depth_m", "timestamp", "GR_API", "K_pct", "U_ppm", "Th_ppm",
           "K_pct_err", "U_ppm_err", "Th_ppm_err", "counts", "live_s", "dead_s", "chi2", "speed_m_min",
           "voltage_V", "current_mA", "qc_flags", "manual", "despiked"]
    assert header[:len(old)] == old
    assert "original_depth_m" in header[len(old):]
