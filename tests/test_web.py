import logging
from threading import Thread
from urllib.request import urlopen

from werkzeug.serving import make_server

from zeitgeister.config import load_config
from zeitgeister.web import create_app
from zeitgeister.web.logging import QuietProbeRequestHandler


def test_index_renders_template_with_stylesheet(config_yaml):
    client = create_app(load_config(config_yaml)).test_client()

    page = client.get("/")

    assert "<h1>Test</h1>" in page.text
    with client.get("/static/css/style.css") as stylesheet:
        assert stylesheet.status_code == 200


def test_probes_return_200_without_access_log(config_yaml, caplog):
    server = make_server(
        "127.0.0.1",
        0,
        create_app(load_config(config_yaml)),
        request_handler=QuietProbeRequestHandler,
    )
    thread = Thread(target=server.serve_forever)
    thread.start()
    try:
        with caplog.at_level(logging.INFO, logger="werkzeug"):
            for path in ("/livez", "/readyz?verbose=1", "/healthz", "/"):
                url = f"http://127.0.0.1:{server.server_port}{path}"
                with urlopen(url, timeout=5) as response:
                    assert response.status == 200
    finally:
        server.shutdown()
        thread.join()
        server.server_close()

    assert "/livez" not in caplog.text
    assert "/readyz" not in caplog.text
    assert "/healthz" not in caplog.text
    assert "GET / " in caplog.text


def test_healthz(config_yaml):
    app = create_app(load_config(config_yaml))

    response = app.test_client().get("/healthz")

    assert response.status_code == 200
    assert response.get_json() == {"status": "ok"}
