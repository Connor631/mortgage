import json
import os
from dataclasses import dataclass
from urllib.parse import quote_plus
from typing import Any, Optional, Mapping, Sequence


@dataclass(frozen=True)
class AppRunConfig:
    debug: bool = True
    host: str = "127.0.0.1"
    port: int = 5000
    secret_key: str = ""


@dataclass(frozen=True)
class DatabaseConfig:
    url: str = "sqlite:///mortgage.db"


@dataclass(frozen=True)
class SmtpConfig:
    password: str = ""
    sender: str = ""


@dataclass(frozen=True)
class SchedulerConfig:
    default_cron_expr: str = "0 8 1 * *"


@dataclass(frozen=True)
class AuthUserConfig:
    username: str
    password: str


@dataclass(frozen=True)
class AuthConfig:
    # 小规模内部使用：采用“用户名/密码”登录，订阅时校验会话。
    # 若 enabled=False，则不强制登录（仍可通过订阅确认码门禁）。
    enabled: bool = False
    users: tuple[AuthUserConfig, ...] = ()


@dataclass(frozen=True)
class SubscriptionConfig:
    # 订阅确认码：用户输入正确才允许写入订阅相关数据。
    # 如果该值为空，后端会拒绝订阅写入（仅允许“仅计算”）。
    confirm_code: str = ""


@dataclass(frozen=True)
class ExternalMySQLConfig:
    host: str
    port: int
    account: str
    pwd: str
    database: str


def build_sqlalchemy_database_uri(cfg: "Config") -> str:
    """优先使用 config.json 的 sql_config（MySQL），否则回退到 database.url（SQLite 等）。"""
    if cfg.sql_config is None:
        return cfg.database.url

    sql_cfg = cfg.sql_config
    # 注意：密码里可能含有 @/: 等特殊字符，需要 URL encode
    user_enc = quote_plus(sql_cfg.account)
    pwd_enc = quote_plus(sql_cfg.pwd)
    db_name = sql_cfg.database
    return (
        f"mysql+pymysql://{user_enc}:{pwd_enc}@{sql_cfg.host}:{sql_cfg.port}/{db_name}"
        f"?charset=utf8mb4"
    )


@dataclass(frozen=True)
class Config:
    """应用配置（唯一来源：config.json）。"""

    app: AppRunConfig
    database: DatabaseConfig
    smtp: SmtpConfig
    scheduler: SchedulerConfig
    sql_config: Optional[ExternalMySQLConfig] = None
    auth: AuthConfig = AuthConfig()
    subscription: SubscriptionConfig = SubscriptionConfig()


def _default_config_path() -> str:
    env_path = os.environ.get("APP_CONFIG_PATH")
    if env_path:
        return env_path
    base_dir = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base_dir, "config.json")


def _get(d: dict[str, Any], key: str, default: Any) -> Any:
    v = d.get(key, default)
    return default if v is None else v


def load_config(config_path: Optional[str] = None) -> Config:
    path = config_path or _default_config_path()
    with open(path, "r", encoding="utf-8") as f:
        data: dict[str, Any] = json.load(f) or {}

    app_d = data.get("app") or {}
    db_d = data.get("database") or {}
    smtp_d = data.get("smtp") or {}
    sched_d = data.get("scheduler") or {}

    app_cfg = AppRunConfig(
        debug=bool(_get(app_d, "debug", True)),
        host=str(_get(app_d, "host", "127.0.0.1")),
        port=int(_get(app_d, "port", 5000)),
        secret_key=str(_get(app_d, "secret_key", "")),
    )
    db_cfg = DatabaseConfig(url=str(_get(db_d, "url", "sqlite:///mortgage.db")))
    smtp_cfg = SmtpConfig(
        password=str(_get(smtp_d, "password", "")),
        sender=str(_get(smtp_d, "sender", "")),
    )
    scheduler_cfg = SchedulerConfig(default_cron_expr=str(_get(sched_d, "default_cron_expr", "0 8 1 * *")))

    sql_d = data.get("sql_config")
    sql_cfg: Optional[ExternalMySQLConfig]
    if isinstance(sql_d, dict) and sql_d:
        sql_cfg = ExternalMySQLConfig(
            host=str(sql_d["host"]),
            port=int(sql_d["port"]),
            account=str(sql_d["account"]),
            pwd=str(sql_d["pwd"]),
            database=str(_get(sql_d, "database", "loan")),
        )
    else:
        sql_cfg = None

    auth_d = data.get("auth") or {}
    enabled = bool(_get(auth_d, "enabled", False))
    users_val = auth_d.get("users") if isinstance(auth_d, dict) else None
    users: list[AuthUserConfig] = []
    if isinstance(users_val, Sequence) and not isinstance(users_val, (str, bytes)):
        for u in users_val:
            if not isinstance(u, dict):
                continue
            username = str(u.get("username") or "")
            password = str(u.get("password") or "")
            if username and password:
                users.append(AuthUserConfig(username=username, password=password))
    elif isinstance(users_val, Mapping):
        for username, password in users_val.items():
            username_s = str(username or "")
            password_s = str(password or "")
            if username_s and password_s:
                users.append(AuthUserConfig(username=username_s, password=password_s))

    auth_cfg = AuthConfig(enabled=enabled, users=tuple(users))

    sub_d = data.get("subscription") or {}
    subscription_cfg = SubscriptionConfig(confirm_code=str(_get(sub_d, "confirm_code", "")))

    return Config(
        app=app_cfg,
        database=db_cfg,
        smtp=smtp_cfg,
        scheduler=scheduler_cfg,
        sql_config=sql_cfg,
        auth=auth_cfg,
        subscription=subscription_cfg,
    )


config = load_config()

