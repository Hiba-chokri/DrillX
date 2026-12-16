"""Declared provenance is preserved; unknown and mixed provenance is reported, not guessed."""
from pathlib import Path

import pytest

from drillx.exports import table_csv
from drillx.ingest import load_files
from drillx.readers import parse_csv, parse_tfd

ROOT = Path(__file__).resolve().parents[2]


def test_synthetic_example_is_labelled_synthetic():
    path = ROOT / "source" / "examples" / "SYNTHETIC02_UP_measurements.csv"
    data = parse_csv(path.read_bytes(), path.name)
    assert data["metadata"]["data_origin"] == "synthetic"
    assert data["metadata"]["data_origin_source"] == "data_origin column"
    assert {r["data_origin"] for r in data["raw"]} == {"synthetic"}


def test_s5_tfd_is_a_field_acquisition(s5_tfd_bytes):
    data = parse_tfd(s5_tfd_bytes, "S5_UP.tfd")
    assert data["metadata"]["data_origin"] == "field"
    assert data["metadata"]["data_origin_source"] == "TFD acquisition file"


def test_csv_without_declaration_is_unknown_not_field():
    data = parse_csv((ROOT / "source" / "S5_measurements.csv").read_bytes(), "S5_measurements.csv")
    assert data["metadata"]["data_origin"] == "unknown"
    assert "not declared" in data["metadata"]["data_origin_source"]


def test_mixed_declarations_are_reported_per_row():
    data = parse_csv(b"sample,depth_m,K_pct,data_origin\n0,1,1,synthetic\n1,0.95,1,field\n2,0.9,1,\n", "mixed.csv")
    assert data["metadata"]["data_origin"] == "mixed"
    assert [r["data_origin"] for r in data["raw"]] == ["synthetic", "field", "unknown"]
    assert any("mixed" in note.lower() for note in data["metadata"]["warnings"])


def test_origin_is_not_a_spectrum_or_measurement_curve():
    data = parse_csv(b"sample,depth_m,K_pct,data_origin\n0,1,1,Synthetic\n", "case.csv")
    assert data["metadata"]["data_origin"] == "synthetic"
    assert data["input"]["cells"] == []


def test_export_keeps_row_origin(synthetic_dataset):
    from drillx.corrections import apply
    apply(synthetic_dataset)
    header, first = table_csv(synthetic_dataset["processed"]).decode().splitlines()[:2]
    assert header.split(",")[-1] == "data_origin"
    assert first.split(",")[-1] == "synthetic"


def test_reimport_of_export_keeps_origin(synthetic_dataset):
    from drillx.corrections import apply
    apply(synthetic_dataset)
    again = load_files([("corrected_measurements.csv", table_csv(synthetic_dataset["processed"]))])
    assert again["metadata"]["data_origin"] == "synthetic"


@pytest.mark.parametrize("token, expected", [("synthetic", "synthetic"), ("FIELD", "field"),
                                             ("simulated", "synthetic"), ("measured", "field"), ("demo", "demo")])
def test_declared_labels_are_normalised(token, expected):
    data = parse_csv(f"sample,depth_m,K_pct,data_origin\n0,1,1,{token}\n".encode(), "x.csv")
    assert data["metadata"]["data_origin"] == expected
