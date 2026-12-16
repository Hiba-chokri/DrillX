"""The browser shell loads its HTML, JavaScript, CSS and icon through the server."""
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
