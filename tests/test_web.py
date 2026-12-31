from zeitgeister.config import load_config
from zeitgeister.web import create_app


def test_healthz(config_yaml):
    app = create_app(load_config(config_yaml))

    response = app.test_client().get("/healthz")

    assert response.status_code == 200
    assert response.get_json() == {"status": "ok"}
