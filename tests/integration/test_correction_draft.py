"""The Correct screen rehearses a draft on the server: the number it shows is the number that is saved."""
import json
import threading
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

import server
from drillx.readers.common import CURVES

EXAMPLES = Path(__file__).resolve().parents[2] / "source" / "examples"
FROM_COUNTS = 194.94686427
EDIT = {"sample": 120, "field": "GR_API", "value": FROM_COUNTS, "reason": "Recalculated from 479 counts."}
SMOOTH = {"smooth_m": 0.25, "despike": True}


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "DATA_DIR", tmp_path / "datasets")
    httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()

    def call(path, body=None):
        if isinstance(body, dict):
            body = json.dumps(body).encode()
        with urlopen(Request(f"http://127.0.0.1:{httpd.server_port}{path}", data=body), timeout=30) as response:
            return json.loads(response.read())
    yield call
    httpd.shutdown()
    httpd.server_close()
    thread.join()


@pytest.fixture
def run(api):
    data = api("/api/upload?filename=SYNTHETIC02_UP_measurements.csv&gr_factor=0.599799",
               (EXAMPLES / "SYNTHETIC02_UP_measurements.csv").read_bytes())
    for name in ("SYNTHETIC02_UP_raw_spectrum.csv", "SYNTHETIC02_UP_stabilized_spectrum.csv"):
        data = api(f"/api/datasets/{data['id']}/spectra?filename={name}", (EXAMPLES / name).read_bytes())
    return data


def cells(changes):
    return {(c["sample"], c["field"]): c for c in changes}


def row(data, sample):
    return next(r for r in data["processed"] if r["sample"] == sample)


@pytest.mark.http
def test_rehearsal_equals_the_saved_result_and_saves_nothing(api, run, tmp_path):
    path = f"/api/datasets/{run['id']}"
    stored = tmp_path / "datasets" / run["id"] / "dataset.json"
    before = stored.read_bytes()
    spike = next(s for s in run_suggestions(api, path) if s["eligible"] and s["sample"] == 182)
    draft = {"options": SMOOTH, "edits": [EDIT],
             "approvals": [{"sample": 182, "field": spike["field"], "value": spike["suggested"]}]}
    rehearsed = api(path + "/preview", draft)
    assert stored.read_bytes() == before
    assert rehearsed["stale"] == []
    saved = api(path + "/process", draft)
    assert saved["changes"] == rehearsed["changes"]
    assert cells(saved["changes"])[(120, "GR_API")]["kind"] == "manual"
    assert cells(saved["changes"])[(182, spike["field"])]["kind"] == "spike_approved+smoothing"


def run_suggestions(api, path, edits=()):
    return api(path + "/preview", {"options": {}, "edits": list(edits)})["suggestions"]


@pytest.mark.http
def test_manual_value_survives_smoothing_and_every_row_stays(api, run):
    data = api(f"/api/datasets/{run['id']}/process", {"options": SMOOTH, "edits": [EDIT], "approvals": []})
    assert row(data, 120)["GR_API"] == FROM_COUNTS
    assert len(data["processed"]) == len(data["raw"]) == 301
    assert data["raw"] == run["raw"]
    assert row(data, 240)["GR_API"] is None and row(data, 240)["counts"] is None
    assert data["spectra"][240] is None and row(data, 100)["U_ppm"] is None
    assert len(data["issues"]) == 6, "original warnings stay after a correction"


@pytest.mark.http
def test_an_unchosen_suggestion_changes_nothing(api, run):
    path = f"/api/datasets/{run['id']}"
    assert any(s["sample"] == 120 and s["eligible"] for s in run_suggestions(api, path))
    data = api(path + "/process", {"options": {"despike": True}, "edits": [], "approvals": []})
    assert data["changes"] == [] and row(data, 120)["GR_API"] == 779.78745708


@pytest.mark.http
def test_reset_keeps_the_audit_history(api, run):
    path = f"/api/datasets/{run['id']}/process"
    api(path, {"options": {}, "edits": [EDIT]})
    data = api(path, {"options": {}, "edits": [], "approvals": []})
    assert [len(entry["edits"]) for entry in data["history"]] == [0, 1, 0]
    assert data["history"][1]["edits"][0]["reason"] == EDIT["reason"]
    assert [{f: r[f] for f in CURVES} for r in data["processed"]] == [{f: r[f] for f in CURVES} for r in data["raw"]]


@pytest.mark.http
def test_a_moved_median_withdraws_the_approval_instead_of_changing_it(api, run):
    path = f"/api/datasets/{run['id']}"
    spike = next(s for s in run_suggestions(api, path) if s["eligible"] and s["sample"] == 182 and s["field"] == "GR_API")
    approval = {"sample": 182, "field": "GR_API", "value": spike["suggested"]}
    for value in (90, 118.0, 119.5, 140):
        edit = {"sample": 183, "field": "GR_API", "value": value, "reason": "moves the neighbours"}
        now = [s for s in run_suggestions(api, path, [edit]) if s["sample"] == 182 and s["field"] == "GR_API"]
        if not now or now[0]["suggested"] != spike["suggested"]:
            break
    else:
        pytest.fail("the test edit must move the median")
    draft = {"options": {"despike": True}, "edits": [edit], "approvals": [approval]}
    rehearsed = api(path + "/preview", draft)
    assert [(s["sample"], s["field"]) for s in rehearsed["stale"]] == [(182, "GR_API")]
    assert (182, "GR_API") not in cells(rehearsed["changes"])
    with pytest.raises(HTTPError) as error:
        api(path + "/process", draft)
    assert error.value.code == 400
    assert len(api(path)["history"]) == 1


@pytest.mark.http
@pytest.mark.parametrize("approvals", ["all", {"sample": 1}, 5])
def test_malformed_approvals_are_refused(api, run, approvals):
    with pytest.raises(HTTPError) as error:
        api(f"/api/datasets/{run['id']}/preview", {"options": {}, "edits": [], "approvals": approvals})
    assert error.value.code == 400


@pytest.mark.http
def test_unusable_approvals_are_listed_as_stale(api, run):
    reply = api(f"/api/datasets/{run['id']}/preview",
                {"options": {}, "edits": [], "approvals": [{"sample": 0, "field": "K_pct"}, "x"]})
    assert len(reply["stale"]) == 2 and reply["changes"] == []
