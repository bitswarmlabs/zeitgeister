from flask import Flask, render_template

from zeitgeister.config import Config


def create_app(config: Config) -> Flask:
    app = Flask(__name__)
    app.config["ZEITGEISTER_CONFIG"] = config

    @app.get("/")
    def index() -> str:
        return render_template("index.html", name=config.name)

    @app.get("/healthz")
    @app.get("/livez")
    @app.get("/readyz")
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    return app
