from typing import Any, Dict, Optional

import pandas as pd
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine

from config import config

class SQLUtil:
    """外部 MySQL 的简单 SQL 工具类（配置来源：config.json）。"""

    @classmethod
    def _build_connection_url(cls, database: str) -> str:
        cfg = config.sql_config
        if cfg is None:
            raise RuntimeError("缺少外部 MySQL 配置：请在 config.json 中配置 sql_config（host/port/account/pwd）")
        return (
            f"mysql+pymysql://{cfg.account}:{cfg.pwd}"
            f"@{cfg.host}:{cfg.port}/{database}?charset=utf8mb4"
        )

    @classmethod
    def _get_engine(cls, database: str) -> Engine:
        url = cls._build_connection_url(database)
        return create_engine(url)

    @classmethod
    def read_to_df(
        cls,
        sql: str,
        database: str,
        params: Optional[Dict[str, Any]] = None,
    ) -> pd.DataFrame:
        """执行查询 SQL，返回 DataFrame。

        :param sql: SQL 语句
        :param database: 数据库名
        :param params: 可选的 SQL 参数（占位符参数）
        """
        engine = cls._get_engine(database)
        with engine.connect() as conn:
            df = pd.read_sql(sql, conn, params=params)
        return df

    @classmethod
    def write_df(
        cls,
        df: pd.DataFrame,
        table: str,
        database: str,
        if_exists: str = "append",
        index: bool = False,
        chunksize: Optional[int] = None,
    ) -> None:
        """将 DataFrame 写入指定库/表。

        :param df: 要写入的 DataFrame
        :param table: 目标表名
        :param database: 数据库名
        :param if_exists: 如果表已存在，处理方式（'fail' / 'replace' / 'append'）
        :param index: 是否写入索引
        :param chunksize: 分批写入的批大小
        """
        engine = cls._get_engine(database)
        df.to_sql(
            name=table,
            con=engine,
            if_exists=if_exists,
            index=index,
            chunksize=chunksize,
        )

