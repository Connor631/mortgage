from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate

from config import config, build_sqlalchemy_database_uri


db = SQLAlchemy()
migrate = Migrate()


def create_app() -> Flask:
    # 模板目录位于项目根目录下的 templates
    # 静态资源目录位于项目根目录下的 static
    app = Flask(
        __name__,
        template_folder="../templates",
        static_folder="../static",
        static_url_path="/static",
    )

    # Flask session / flash 需要 SECRET_KEY
    app.secret_key = config.app.secret_key or "dev-secret-key-change-me"

    # 优先连接 config.json 的 sql_config（MySQL），否则使用本地 SQLite
    app.config["SQLALCHEMY_DATABASE_URI"] = build_sqlalchemy_database_uri(config)
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

    db.init_app(app)
    migrate.init_app(app, db)

    from . import models  # noqa: F401
    from .routes import main_bp

    app.register_blueprint(main_bp)

    return app

