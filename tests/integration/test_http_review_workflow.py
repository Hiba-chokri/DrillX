"""HTTP routes for validation, preview/approval, calibration, replay and saved-dataset upgrade."""
import io
import json
import threading
import zipfile
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

import server

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = ROOT / "source" / "examples"
CASES = ROOT / "tests" / "fixtures" / "qc_cases"


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "DATA_DIR", tmp_path / "datasets")
    httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{httpd.server_port}"

    def call(path, body=None, raw=False):
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode()
        with urlopen(Request(base + path, data=body), timeout=30) as response:
            content = response.read()
            return content if raw else json.loads(content)
    yield call
    httpd.shutdown()
    httpd.server_close()
    thread.join()


def _upload_synthetic(api, factor="0.599799"):
    query = f"&gr_factor={factor}" if factor else ""
    data = api(f"/api/upload?filename=SYNTHETIC02_UP_measurements.csv{query}",
               (EXAMPLES / "SYNTHETIC02_UP_measurements.csv").read_bytes())
    for name in ("SYNTHETIC02_UP_raw_spectrum.csv", "SYNTHETIC02_UP_stabilized_spectrum.csv"):
        data = api(f"/api/datasets/{data['id']}/spectra?filename={name}", (EXAMPLES / name).read_bytes())
    return data


@pytest.mark.http
def test_upload_reports_validation_issues(api):
    data = _upload_synthetic(api)
    assert sorted({i["sample"] for i in data["issues"]}) == [60, 100, 120, 180, 210, 240]
    assert data["checks"]["gr_consistency"]["status"] == "run"
    assert data["checks"]["spectrum_totals"]["status"] == "run"
    assert data["metadata"]["calibration"]["GR_factor"] == 0.599799
    assert data["processed"][120]["qc_flags"] == ["GR disagrees with counts"]


@pytest.mark.http
def test_calibration_can_be_added_after_upload(api):
    data = _upload_synthetic(api, factor="")
    assert data["checks"]["gr_consistency"]["status"] == "skipped"
    data = api(f"/api/datasets/{data['id']}/calibration", {"gr_factor": 0.599799})
    assert any(i["code"] == "gr_mismatch" and i["sample"] == 120 for i in data["issues"])


@pytest.mark.http
def test_preview_then_approve_then_reset(api):
    data = _upload_synthetic(api)
    path = f"/api/datasets/{data['id']}"
    suggestions = api(path + "/preview", {"options": {"despike": True}})["suggestions"]
    target = next(s for s in suggestions if s["eligible"])
    processed = api(path + "/process", {"options": {"despike": True}, "edits": [],
                                        "approvals": [{"sample": target["sample"], "field": target["field"]}]})
    assert processed["processed"][target["index"]][target["field"]] == target["suggested"]
    assert len(processed["changes"]) == 1
    bundle = zipfile.ZipFile(io.BytesIO(api(path + "/export/zip", raw=True)))
    assert {"changes.csv", "validation_issues.csv"} <= set(bundle.namelist())
    assert str(target["sample"]) in bundle.read("changes.csv").decode()
    changes = api(path + "/export/changes", raw=True).decode().splitlines()
    assert len(changes) == 2
    reset = api(path + "/process", {"options": {}, "edits": []})
    assert reset["changes"] == [] and len(reset["history"]) == 3
    with pytest.raises(HTTPError) as error:
        api(path + "/process", {"options": {}, "approvals": [{"sample": 0, "field": "K_pct"}]})
    assert error.value.code == 400


@pytest.mark.http
def test_rejection_reports_row_and_field(api):
    data = api("/api/upload?filename=measurements.csv", (CASES / "24_wrong_depth" / "measurements.csv").read_bytes())
    with pytest.raises(HTTPError) as error:
        api(f"/api/datasets/{data['id']}/spectra?filename=raw.csv",
            (CASES / "24_wrong_depth" / "raw_spectrum.csv").read_bytes())
    body = json.load(error.value)
    assert (body["row"], body["field"], body["stage"]) == (8, "depth_m", "raw_spectrum")


@pytest.mark.http
def test_failed_attachment_leaves_saved_dataset_unchanged(api, tmp_path):
    data = api("/api/sample", b"")
    folder = tmp_path / "datasets" / data["id"]
    before = (folder / "dataset.json").read_bytes()
    lines = (ROOT / "source" / "S5_raw_spectrum.csv").read_bytes().splitlines()
    cells = lines[3].split(b",")
    cells[20] = str(int(cells[20]) + 3).encode()
    with pytest.raises(HTTPError) as error:
        api(f"/api/datasets/{data['id']}/spectra?filename=conflict.csv", b"\n".join([lines[0], lines[1], b",".join(cells)]))
    assert error.value.code == 400
    assert (folder / "dataset.json").read_bytes() == before
    assert not list(folder.glob("attachment_*"))
    again = api(f"/api/datasets/{data['id']}")
    assert sum(s is not None for s in again["spectra"]) == 459
    merged = api(f"/api/datasets/{data['id']}/spectra?filename=one.csv", b"\n".join(lines[:2]))
    assert sum(s is not None for s in merged["spectra"]) == 459
    assert merged["spectra"] == data["spectra"]


@pytest.mark.http
def test_data_origin_survives_upload_reload_and_exports(api):
    synthetic = _upload_synthetic(api)
    assert synthetic["metadata"]["data_origin"] == "synthetic"
    reloaded = api(f"/api/datasets/{synthetic['id']}")
    assert reloaded["metadata"]["data_origin"] == "synthetic"
    exported = api(f"/api/datasets/{synthetic['id']}/export/csv", raw=True).decode().splitlines()
    assert exported[0].endswith(",data_origin") and exported[1].endswith(",synthetic")
    history = json.loads(api(f"/api/datasets/{synthetic['id']}/export/json", raw=True))
    assert history["metadata"]["data_origin"] == "synthetic"
    s5 = api("/api/sample", b"")
    assert s5["metadata"]["data_origin"] == "field"
    s5_csv = api("/api/upload?filename=S5_measurements.csv", (ROOT / "source" / "S5_measurements.csv").read_bytes())
    assert s5_csv["metadata"]["data_origin"] == "unknown"


@pytest.mark.http
def test_reload_corrects_origin_saved_by_earlier_version(api, tmp_path):
    synthetic = _upload_synthetic(api)
    s5 = api("/api/sample", b"")
    for data, wrong in ((synthetic, "field"), (s5, None)):
        path = tmp_path / "datasets" / data["id"] / "dataset.json"
        stored = json.loads(path.read_text())
        stored["metadata"].pop("data_origin_source")
        if wrong:
            stored["metadata"]["data_origin"] = wrong  # what the earlier draft wrote for every upload
        else:
            stored["metadata"].pop("data_origin")
        for row in stored["raw"]:
            row.pop("data_origin", None)
        path.write_text(json.dumps(stored))
        before = path.read_bytes()
        loaded = api(f"/api/datasets/{data['id']}")
        assert path.read_bytes() == before  # upgrade happens in memory only
        expected = "synthetic" if data is synthetic else "field"
        assert loaded["metadata"]["data_origin"] == expected
        if data is synthetic:
            assert {r["data_origin"] for r in loaded["raw"]} == {"synthetic"}


@pytest.mark.http
@pytest.mark.parametrize("value", [None, 12, ["S5"], {"x": 1}], ids=["null", "number", "list", "object"])
def test_hole_id_must_be_text(api, value):
    data = api("/api/upload?filename=m.csv", b"sample,depth_m,K_pct\n0,1,1\n1,0.9,2\n")
    with pytest.raises(HTTPError) as error:
        api(f"/api/datasets/{data['id']}/process", {"options": {}, "edits": [], "metadata": {"hole_id": value}})
    assert error.value.code == 400
    assert api(f"/api/datasets/{data['id']}")["metadata"]["hole_id"] == "m"


@pytest.mark.http
def test_replay_route(api):
    data = _upload_synthetic(api)
    timeline = api(f"/api/datasets/{data['id']}/replay")
    assert timeline["label"] == "Recorded replay" and timeline["live"] is False
    assert len(timeline["frames"]) == 301 and timeline["median_interval_s"] == pytest.approx(1.5)


@pytest.mark.http
def test_dataset_saved_by_earlier_version_is_upgraded_without_rewrite(api, tmp_path):
    data = _upload_synthetic(api)
    folder = tmp_path / "datasets" / data["id"]
    stored = json.loads((folder / "dataset.json").read_text())
    for key in ("issues", "checks", "approvals", "changes"):
        stored.pop(key)
    stored["options"]["despike"] = True  # the old filter replaced values silently
    for row in stored["processed"]:
        for key in ("status", "original_flags", "manual_fields", "original_depth_m"):
            row.pop(key)
    (folder / "dataset.json").write_text(json.dumps(stored))
    before = (folder / "dataset.json").read_bytes()
    loaded = api(f"/api/datasets/{data['id']}")
    assert (folder / "dataset.json").read_bytes() == before
    assert loaded["approvals"] == [] and loaded["changes"] == []
    assert loaded["processed"][120]["GR_API"] == pytest.approx(779.78745708)
    assert loaded["processed"][60]["status"]["K_pct"] == "suspicious"
