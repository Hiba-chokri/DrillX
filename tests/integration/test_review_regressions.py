"""The four December review checks, unchanged in substance, with repository-relative paths.

Source: outputs/test_drillx_review.py. Assertions are preserved.
"""
from pathlib import Path

import server
from drillx.fault_injection import run_trial
from drillx.ingest import load_files
from drillx.readers import attach_spectra

ROOT = Path(__file__).resolve().parents[2]


def files():
    return [(p.name, p.read_bytes()) for p in sorted((ROOT / "source").glob("S5*.csv"))]


def test_current_s5_csv_supports_default_lab_options():
    result = run_trial(files(), ["spike", "text_value", "time_reversal", "frozen_signal"], 0.02, 42, 0.599799)
    assert not result["report"]["rejected"]
    assert {e["type"] for e in result["answer_key"]} == {"spike", "text_value", "time_reversal", "frozen_signal"}


def test_supported_s5_gamma_request_creates_events():
    result = run_trial(files(), ["spike"], 0.02, 42, 0.599799)
    assert result["answer_key"], "Spike test silently injected zero events"


def test_partial_attachment_preserves_other_channels():
    data = load_files([("S5_UP.tfd", (ROOT / "source" / "S5_UP.tfd").read_bytes())])
    assert sum(x is not None for x in data["spectra"]) == 459
    first = b"\n".join((ROOT / "source" / "S5_raw_spectrum.csv").read_bytes().splitlines()[:2])
    try:
        attach_spectra(data, first, "partial.csv")
    except server.DataError:
        pass
    assert sum(x is not None for x in data["spectra"]) == 459


def test_synthetic_csv_keeps_origin(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "DATA_DIR", tmp_path)
    path = ROOT / "source" / "examples" / "SYNTHETIC02_UP_measurements.csv"
    data = server.create(path.read_bytes(), path.name, 0.599799)
    assert data["metadata"]["data_origin"] == "synthetic"
