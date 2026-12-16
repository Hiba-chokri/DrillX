"""The browser shell loads its HTML, JavaScript, CSS and icon through the server."""
import json
import threading
from urllib.request import urlopen

import pytest

import server


@pytest.fixture(scope="module")
def base_url():
    httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{httpd.server_port}"
    httpd.shutdown()
    httpd.server_close()
    thread.join()


@pytest.mark.http
@pytest.mark.parametrize("route, mime", [
    ("/", "text/html"), ("/js/app.js", "javascript"), ("/css/styles.css", "text/css"),
    ("/images/favicon.svg", "image/svg+xml"),
    ("/js/preview.js", "javascript"), ("/js/waterfall.js", "javascript"),
    ("/css/workspace.css", "text/css"),
    ("/css/correct.css", "text/css"), ("/css/trial.css", "text/css"),
    ("/js/correct.js", "javascript"), ("/js/trial.js", "javascript"),
    ("/js/log-view.js", "javascript"), ("/js/notice.js", "javascript"),
    ("/css/review.css", "text/css"),
    ("/images/ridge.webp", "image/webp"), ("/fonts/geist-latin.woff2", "font/woff2"),
    ("/app.js", "javascript"), ("/styles.css", "text/css"), ("/favicon.svg", "image/svg+xml"),
])
def test_static_route_is_served(base_url, route, mime):
    with urlopen(base_url + route, timeout=10) as response:
        assert response.status == 200
        assert mime in response.headers["Content-Type"]
        assert response.read()


@pytest.mark.http
def test_unknown_static_path_is_not_found(base_url):
    from urllib.error import HTTPError
    with pytest.raises(HTTPError) as error:
        urlopen(base_url + "/../server.py", timeout=10)
    assert error.value.code == 404


@pytest.mark.http
def test_sample_preview_is_read_only_and_matches_the_log(base_url, tmp_path, monkeypatch):
    monkeypatch.setattr(server, "DATA_DIR", tmp_path)
    with urlopen(base_url + "/api/sample/preview", timeout=10) as response:
        preview = json.load(response)
    assert not list(tmp_path.iterdir())
    reference = server.parse_tfd((server.ROOT / "source" / "S5_UP.tfd").read_bytes(), "S5_UP.tfd")
    assert len(preview) == len(reference["raw"]) == 460
    assert preview[-1]["GR_API"] is None
    for point, row in zip(preview, sorted(reference["raw"], key=lambda r: r["depth_m"])):
        assert set(point) == {"sample", "depth_m", *server.CURVES}
        for key, value in point.items():
            assert value == pytest.approx(row[key], abs=1e-7), (point["sample"], key)
