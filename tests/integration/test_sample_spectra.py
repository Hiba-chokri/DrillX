"""GET /api/sample/spectra serves the S5 packets read-only, with a missing packet as null."""
import csv
import hashlib
import json
import threading
from urllib.error import HTTPError
from urllib.request import urlopen

import pytest

import server

SOURCE = server.ROOT / "source"
GUARDED = ("S5_UP.tfd", "S5_measurements.csv")


@pytest.fixture(scope="module")
def base_url():
    httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{httpd.server_port}"
    httpd.shutdown()
    httpd.server_close()
    thread.join()


def fetch(base_url, route):
    with urlopen(base_url + route, timeout=30) as response:
        return json.load(response)


def digests():
    return {name: hashlib.sha256((SOURCE / name).read_bytes()).hexdigest() for name in GUARDED}


@pytest.fixture(scope="module")
def payload(base_url, tmp_path_factory):
    # Module-scoped, so patch by hand; nothing may touch .drillx.
    patch = pytest.MonkeyPatch()
    data_dir = tmp_path_factory.mktemp("datasets")
    patch.setattr(server, "DATA_DIR", data_dir)
    patch.setattr(server, "TEST_RUNS_DIR", tmp_path_factory.mktemp("test-runs"))
    before = digests()
    spectra = fetch(base_url, "/api/sample/spectra")
    preview = fetch(base_url, "/api/sample/preview")
    after = digests()
    patch.undo()
    return {"spectra": spectra, "preview": preview, "data_dir": data_dir, "before": before, "after": after}


@pytest.fixture
def spectra(payload):
    return payload["spectra"]


@pytest.fixture
def by_sample(payload):
    return {row["sample"]: row for row in payload["spectra"]}, {row["sample"]: row for row in payload["preview"]}


@pytest.mark.http
def test_shape_and_order(spectra):
    assert len(spectra) == 460
    assert all(set(row) == {"sample", "depth_m", "spectrum"} for row in spectra)
    present = [row["spectrum"] for row in spectra if row["spectrum"] is not None]
    assert len(present) == 459
    assert all(len(s) == 512 and all(type(v) is int and v >= 0 for v in s) for s in present)
    depths = [row["depth_m"] for row in spectra]
    assert depths == sorted(depths)


@pytest.mark.http
def test_matches_parse_tfd_and_raw_spectrum_csv(spectra):
    data = server.parse_tfd((SOURCE / "S5_UP.tfd").read_bytes(), "S5_UP.tfd")
    expected = {row["sample"]: (row["depth_m"], spectrum) for row, spectrum in zip(data["raw"], data["spectra"])}
    with (SOURCE / "S5_raw_spectrum.csv").open(newline="") as handle:
        table = {int(r["sample"]): r for r in csv.DictReader(handle)}
    assert len(table) == 459
    for row in spectra:
        depth, spectrum = expected[row["sample"]]
        assert (row["depth_m"], row["spectrum"]) == (depth, spectrum)
        record = table.get(row["sample"])
        if spectrum is None:
            assert record is None
        else:
            assert float(record["depth_m"]) == pytest.approx(row["depth_m"], abs=1e-6)
            assert [int(record[f"ch_{i}"]) for i in range(512)] == spectrum


@pytest.mark.http
def test_known_samples_join_the_preview(by_sample):
    spectra, preview = by_sample
    assert spectra[140]["depth_m"] == pytest.approx(15.934, abs=1e-3)
    assert sum(spectra[140]["spectrum"]) == 4501
    assert preview[140]["GR_API"] == pytest.approx(1842.01, abs=0.01)
    assert spectra[0]["depth_m"] == pytest.approx(22.916, abs=1e-3)
    assert spectra[0]["spectrum"] is None
    assert preview[0]["GR_API"] is None
    assert all(isinstance(preview[0][k], float) for k in ("K_pct", "U_ppm", "Th_ppm"))


@pytest.mark.http
def test_agrees_with_preview_and_preview_stays_light(payload):
    spectra, preview = payload["spectra"], payload["preview"]
    assert [r["sample"] for r in spectra] == [r["sample"] for r in preview]
    for a, b in zip(spectra, preview):
        assert a["depth_m"] == pytest.approx(b["depth_m"], abs=1e-4)
        assert "spectrum" not in b


@pytest.mark.http
def test_endpoint_is_read_only(payload):
    assert not list(payload["data_dir"].iterdir())
    assert payload["before"] == payload["after"]


@pytest.mark.http
def test_missing_source_is_a_json_400(base_url, tmp_path, monkeypatch):
    monkeypatch.setattr(server, "ROOT", tmp_path)
    with pytest.raises(HTTPError) as error:
        urlopen(base_url + "/api/sample/spectra", timeout=10)
    assert error.value.code == 400
    assert isinstance(json.load(error.value)["error"], str)
    with urlopen(base_url + "/", timeout=10) as response:
        assert response.status == 200
