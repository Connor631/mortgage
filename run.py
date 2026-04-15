from app import create_app, db
from app.inprocess_scheduler import start_inprocess_scheduler
from app.models import User
from config import config
from sqlalchemy import inspect, text


app = create_app()


def _init_db() -> None:
    with app.app_context():
        db.create_all()
        _ensure_schema_extensions()
        _sync_auth_users()


def _sync_auth_users() -> None:
    """把 config.json 里的 auth.users 同步到 users 表（小规模内部使用）。"""
    cfg_users = getattr(config.auth, "users", ())
    if not cfg_users:
        return

    for u in cfg_users:
        existing = User.query.filter_by(username=u.username).first()
        if existing is None:
            db.session.add(User(username=u.username, password=u.password, active=True))
        else:
            existing.password = u.password
            existing.active = True

    db.session.commit()


def _ensure_schema_extensions() -> None:
    """
    轻量结构补齐：
    - 兼容已有库（create_all 不会自动给旧表 add column）
    - 补充“按用户追踪”所需字段
    """
    engine = db.engine
    inspector = inspect(engine)
    dialect = engine.dialect.name

    def _column_exists(table: str, column: str) -> bool:
        if not inspector.has_table(table):
            return False
        cols = inspector.get_columns(table)
        return any(c.get("name") == column for c in cols)

    # 兼容 SQLite/MySQL 的简单 SQL 类型
    text_type = "TEXT" if dialect == "sqlite" else "VARCHAR(100)"
    datetime_type = "DATETIME"

    alters: list[str] = []
    if not _column_exists("loan_requests", "created_by_username"):
        alters.append(f"ALTER TABLE loan_requests ADD COLUMN created_by_username {text_type}")
    if not _column_exists("subscriptions", "created_by_username"):
        alters.append(f"ALTER TABLE subscriptions ADD COLUMN created_by_username {text_type}")
    if not _column_exists("prepayments", "created_by_username"):
        alters.append(f"ALTER TABLE prepayments ADD COLUMN created_by_username {text_type}")
    if not _column_exists("system_config", "updated_by_username"):
        alters.append(f"ALTER TABLE system_config ADD COLUMN updated_by_username {text_type}")
    if not _column_exists("system_config", "updated_at"):
        alters.append(f"ALTER TABLE system_config ADD COLUMN updated_at {datetime_type}")

    for sql in alters:
        db.session.execute(text(sql))
    if alters:
        db.session.commit()


if __name__ == "__main__":
    _init_db()
    start_inprocess_scheduler(app)
    app.run(debug=config.app.debug, host=config.app.host, port=config.app.port)

