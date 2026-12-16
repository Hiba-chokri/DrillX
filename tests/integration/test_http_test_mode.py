"""Testing mode over HTTP: isolated storage, labelled synthetic output, repeatable scoring."""
import json
import threading
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

import server

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = ROOT / "source" / "examples"


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "DATA_DIR", tmp_path / "datasets")
    monkeypatch.setattr(server, "TEST_RUNS_DIR", tmp_path / "test-runs")
    httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{httpd.server_port}"

    def call(path, body=None):
        if isinstance(body, dict):
            body = json.dumps(body).encode()
        with urlopen(Request(base + path, data=body), timeout=60) as response:
            return json.loads(response.read())
    yield call
    httpd.shutdown()
    httpd.server_close()
    thread.join()


@pytest.mark.http
def test_synthetic_trial_is_isolated_and_repeatable(api, tmp_path):
    request = {"source": "synthetic", "types": ["spike", "text_value", "time_reversal"], "rate": 0.02, "seed": 11}
    first, second = api("/api/test-mode", request), api("/api/test-mode", request)
    assert first["answer_key"] == second["answer_key"]
    assert first["report"]["recall"] == 1.0 and first["synthetic"] is True
    assert "Synthetic" in first["label"]
    assert not (tmp_path / "datasets").exists()
    run_folder = tmp_path / "test-runs" / first["id"]
    assert sorted(p.name for p in run_folder.iterdir())[0].startswith("corrupted_")
    assert (run_folder / "report.json").is_file()
    assert api("/api/test-mode/types")["types"]["spike"]


@pytest.mark.http
def test_trial_on_uploaded_copy_keeps_original(api, tmp_path):
    data = api("/api/upload?filename=SYNTHETIC02_UP_measurements.csv&gr_factor=0.599799",
               (EXAMPLES / "SYNTHETIC02_UP_measurements.csv").read_bytes())
    original = (tmp_path / "datasets" / data["id"] / "original.csv").read_bytes()
    result = api("/api/test-mode", {"source": data["id"], "types": ["negative_value"], "rate": 0.02, "seed": 2})
    assert result["report"]["recall"] == 1.0
    assert (tmp_path / "datasets" / data["id"] / "original.csv").read_bytes() == original


@pytest.mark.http
def test_duplicate_id_trial_scores_rejection_separately(api):
    result = api("/api/test-mode", {"source": "synthetic", "types": ["duplicate_id"], "rate": 0.01, "seed": 5})
    assert result["report"]["rejected"] is True and result["report"]["expected_rejection"] is True
    assert result["report"]["rejection"]["field"] == "sample"


def _upload_s5_csvs(api, factor=None):
    query = f"&gr_factor={factor}" if factor else ""
    data = api(f"/api/upload?filename=S5_measurements.csv{query}", (ROOT / "source" / "S5_measurements.csv").read_bytes())
    for name in ("S5_raw_spectrum.csv", "S5_stabilized_spectrum.csv"):
        data = api(f"/api/datasets/{data['id']}/spectra?filename={name}", (ROOT / "source" / name).read_bytes())
    return data


DEFAULT_TYPES = ["spike", "text_value", "time_reversal", "frozen_signal"]


@pytest.mark.http
def test_current_s5_csv_dataset_with_default_options(api):
    data = _upload_s5_csvs(api)
    result = api("/api/test-mode", {"source": data["id"], "types": DEFAULT_TYPES, "rate": 0.02, "seed": 42})
    by_type = result["report"]["by_type"]
    # No calibration was supplied for this CSV run: spike is explained, not silently empty.
    assert by_type["spike"]["status"] == "untestable" and "calibration" in by_type["spike"]["reason"]
    for kind in ("text_value", "time_reversal", "frozen_signal"):
        assert by_type[kind]["injected"] == by_type[kind]["requested"] > 0
    assert result["report"]["recall"] == 1.0
    assert result["report"]["calibration"]["source"] == "unknown"


@pytest.mark.http
def test_current_s5_csv_dataset_with_supplied_factor_tests_gamma(api):
    data = _upload_s5_csvs(api, factor="0.599799")
    result = api("/api/test-mode", {"source": data["id"], "types": DEFAULT_TYPES, "rate": 0.02, "seed": 42})
    assert {e["type"] for e in result["answer_key"]} == set(DEFAULT_TYPES)
    spikes = [e for e in result["answer_key"] if e["type"] == "spike"]
    assert spikes and all(e["column"] == "GR_API_candidate" for e in spikes)
    assert result["report"]["recall"] == 1.0 and result["report"]["assessable"] is True


@pytest.mark.http
def test_empty_trial_reports_no_score(api):
    data = api("/api/upload?filename=S5_measurements.csv", (ROOT / "source" / "S5_measurements.csv").read_bytes())
    result = api("/api/test-mode", {"source": data["id"], "types": ["spike", "spectrum_mismatch"], "rate": 0.02, "seed": 42})
    report = result["report"]
    assert result["answer_key"] == [] and report["assessable"] is False
    assert report["precision"] is None and report["recall"] is None and report["f1"] is None
    assert "Nothing was scored" in report["message"]


@pytest.mark.http
@pytest.mark.parametrize("seed", [1.7, True, "abc", None, "4"], ids=["fraction", "boolean", "text", "null", "numeric_text"])
def test_invalid_seed_is_rejected_not_truncated(api, seed):
    with pytest.raises(HTTPError) as error:
        api("/api/test-mode", {"source": "synthetic", "types": ["text_value"], "rate": 0.02, "seed": seed})
    assert error.value.code == 400
    assert "seed" in json.load(error.value)["error"].lower()


@pytest.mark.http
@pytest.mark.parametrize("raw_seed", [b"Infinity", b"NaN", b"1e400"], ids=["infinity", "nan", "overflow"])
def test_non_finite_seed_is_a_clear_400(api, raw_seed):
    body = b'{"source":"synthetic","types":["text_value"],"rate":0.02,"seed":' + raw_seed + b"}"
    with pytest.raises(HTTPError) as error:
        api("/api/test-mode", body)
    assert error.value.code == 400


@pytest.mark.http
@pytest.mark.parametrize("raw_rate", [b"Infinity", b"NaN", b"-Infinity"], ids=["infinity", "nan", "minus_infinity"])
def test_non_finite_rate_is_a_clear_400(api, raw_rate):
    body = b'{"source":"synthetic","types":["text_value"],"seed":1,"rate":' + raw_rate + b"}"
    with pytest.raises(HTTPError) as error:
        api("/api/test-mode", body)
    assert error.value.code == 400
    assert "rate" in json.load(error.value)["error"].lower()


@pytest.mark.http
def test_whole_number_seed_given_as_float_is_accepted(api):
    result = api("/api/test-mode", {"source": "synthetic", "types": ["text_value"], "rate": 0.02, "seed": 7.0})
    assert result["seed"] == 7


@pytest.mark.http
def test_tfd_source_is_refused(api):
    data = api("/api/sample", b"")
    with pytest.raises(HTTPError) as error:
        api("/api/test-mode", {"source": data["id"], "types": ["spike"], "rate": 0.02, "seed": 1})
    assert error.value.code == 400
