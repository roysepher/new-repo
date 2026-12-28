"""fe103-reference-api: a small task API for FE103 frontends, built the BE106 way."""
import os

from flask import Flask
from sqlalchemy import inspect, text

from .commands import register_commands
from .config import get_config
from .errors import register_error_handlers
from .extensions import cors, db


def create_app(config_name=None):
    """Application factory.

    config_name is "development", "testing" or "production". When it is None
    (as with `flask --app taskapi run`), APP_CONFIG decides, default "development".
    """
    config = get_config(config_name)
    config.check()

    app = Flask(__name__)
    app.config.from_object(config)
    app.json.sort_keys = False  # keep JSON keys in the order the README shows

    db.init_app(app)
    cors.init_app(
        app,
        origins=app.config["CORS_ORIGINS"],
        allow_headers=["Authorization", "Content-Type"],
        methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    )

    from .routes import BLUEPRINTS
    for blueprint in BLUEPRINTS:
        app.register_blueprint(blueprint)

    register_error_handlers(app)
    register_commands(app)

    if not app.testing and not os.environ.get("JWT_SECRET"):
        app.logger.warning("JWT_SECRET is not set; using an insecure development secret.")

    if app.config["CREATE_TABLES_ON_STARTUP"]:
        with app.app_context():
            db.create_all()  # kept simple on purpose; your BE106 API uses migrations
            _ensure_user_email_column()
            _ensure_habit_create_columns()

    return app


def _ensure_user_email_column():
    columns = {column["name"] for column in inspect(db.engine).get_columns("users")}
    with db.engine.begin() as connection:
        if "email" not in columns:
            connection.execute(text("ALTER TABLE users ADD COLUMN email VARCHAR(254)"))
        connection.execute(text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_users_email ON users (email)"
        ))


def _ensure_habit_create_columns():
    columns = {column["name"] for column in inspect(db.engine).get_columns("habits")}
    with db.engine.begin() as connection:
        if "intervals" not in columns:
            connection.execute(text(
                "ALTER TABLE habits ADD COLUMN intervals VARCHAR(20) NOT NULL DEFAULT 'daily'"
            ))
        if "icon" not in columns:
            connection.execute(text(
                "ALTER TABLE habits ADD COLUMN icon VARCHAR(32) NOT NULL DEFAULT 'run'"
            ))
