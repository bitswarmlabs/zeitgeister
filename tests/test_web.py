import logging
from threading import Thread
from urllib.request import urlopen

from werkzeug.serving import make_server

from zeitgeister.web.logging import QuietProbeRequestHandler


def test_index_renders_template_with_stylesheet(config_yaml, make_app):
    client = make_app(config_yaml).test_client()

    page = client.get("/")

    assert "<h1>Test</h1>" in page.text
    with client.get("/static/css/style.css") as stylesheet:
        assert stylesheet.status_code == 200


def test_probes_return_200_without_access_log(config_yaml, make_app, caplog):
    server = make_server(
        "127.0.0.1",
        0,
        make_app(config_yaml),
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


def test_gallery_page_shows_display_name(config_yaml, make_app):
    text = config_yaml.read_text(encoding="utf-8")
    config_yaml.write_text(
        text.replace("name: Photos", "name: Photos\n    display_name: Holiday Snaps"),
        encoding="utf-8",
    )
    client = make_app(config_yaml).test_client()

    assert "<h1>Holiday Snaps</h1>" in client.get("/Photos/").text


def test_healthz(config_yaml, make_app):
    app = make_app(config_yaml)

    response = app.test_client().get("/healthz")

    assert response.status_code == 200
    assert response.get_json() == {"status": "ok"}
