# 房贷按揭计算 & 提醒服务

这是一个基于 Flask 的房贷按揭计算与还款提醒小应用，支持：

- **等额本息 / 等额本金** 等多种还款方式计算
- **组合贷**（商贷 + 公积金）场景
- **还款计划明细表** 展示和年度统计
- **还款邮件提醒**（订阅后每期发送邮件）
- 通过 `config.json` 中的 `sql_config` 读取外部 MySQL，并使用 `sql_util.SQLUtil` 进行 DataFrame 读写

## 目录结构（简要）

- `run.py`：应用入口，启动 Flask 服务并初始化数据库，同时启动进程内定时调度
- `config.py`：应用配置加载器（默认读取 `config.json`，也支持 `APP_CONFIG_PATH` 指定路径）
- `config.json`：统一配置文件（应用运行参数、数据库、邮件、调度、外部 MySQL 等）
- `sql_util.py`：基于配置的 SQL 工具类，支持 `read_to_df` / `write_df`
- `app/`：
  - `__init__.py`：Flask App & SQLAlchemy 初始化
  - `models.py`：数据库模型（贷款请求、还款计划、订阅、系统配置等）
  - `calculator.py`：按揭计算逻辑
  - `routes.py`：Web 路由与表单处理
  - `email_service.py`：邮件发送与内容构建
  - `scheduler.py`：订阅邮件发送检查逻辑（支持脚本单次执行）
  - `inprocess_scheduler.py`：应用内常驻定时器（每天 16:05 触发检查）

## 安装与本地运行

### 1. 创建并激活虚拟环境（可选）

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# Linux / macOS
source .venv/bin/activate
```

### 2. 安装依赖

```bash
pip install -r requirements.txt
```

### 3. 配置 `config.json`

`config.json` 示例：

```json
{
  "app": {
    "debug": true,
    "host": "127.0.0.1",
    "port": 5000
  },
  "database": {
    "url": "sqlite:///mortgage.db"
  },
  "smtp": {
    "host": "",
    "port": 587,
    "user": "",
    "password": "",
    "from_email": "",
    "use_tls": true
  },
  "scheduler": {
    "default_cron_expr": "0 8 1 * *"
  },
  "subscription": {
    "confirm_code": "123456"
  },
  "auth": {
    "enabled": true,
    "users": [
      {
        "username": "admin",
        "password": "admin"
      }
    ]
  },
  "sql_config": {
    "host": "test.mysql.rds.aliyuncs.com",
    "port": 3306,
    "account": "test",
    "pwd": "pws"
  }
}
```

说明：

- **app**：Flask 运行参数（本地/生产可按需调整）。
- **database.url**：SQLAlchemy 主库连接串，默认使用本地 `sqlite:///mortgage.db`。
- **smtp**：邮件发送配置；若 `host` 或 `from_email` 为空，则不会发送邮件。
- **scheduler.default_cron_expr**：调度默认表达式（当前主要用于展示；实际发送检查由应用内定时器触发）。
- **subscription.confirm_code**：订阅确认码。点击“计算并确认订阅每月还款提醒”后，前端会弹窗让用户输入；后端校验通过才会写入订阅与还款计划明细。
- **auth**：订阅与调度配置的简单账号密码鉴权（小规模内部使用）。
- **sql_config**：外部 MySQL 读写使用（`SQLUtil`）。若不配置则不可调用 `SQLUtil`。

### 4. 运行应用

```bash
python run.py
```

应用默认监听 `http://127.0.0.1:5000/`。

## 使用外部 MySQL 与 `sql_util`

### 1. 确保在 `config.json` 中配置了 `sql_config`

### 2. 读取数据为 DataFrame

```python
from sql_util import SQLUtil

df = SQLUtil.read_to_df(
    sql="SELECT * FROM your_table WHERE id > %(id)s",
    database="your_database",
    params={"id": 1},
)
```

### 3. 将 DataFrame 写入指定表

```python
from sql_util import SQLUtil

SQLUtil.write_df(
    df=df,
    table="your_table",
    database="your_database",
    if_exists="append",  # 或 'replace' / 'fail'
    index=False,
)
```

## 使用 Docker 运行

### 1. 构建镜像

```bash
docker build -t mortgage-app .
```

### 2. 运行容器

```bash
docker run -d -p 5000:5000 --name mortgage-app mortgage-app
```

如需在容器中自定义配置，可以使用挂载方式提供配置文件（推荐用于生产，避免把真实密钥写入 GitHub），例如：

```bash
docker run -d -p 5000:5000 \
  -e APP_CONFIG_PATH=/run/secrets/config.json \
  -v /path/to/your-config.json:/run/secrets/config.json:ro \
  --name mortgage-app mortgage-app
```

## GitHub + 云服务器部署建议

1. 仓库中只保留脱敏模板配置（当前 `config.json` 已为模板值）。
2. 在云服务器单独保存真实配置文件，例如 `/opt/mortgage/config.prod.json`。
3. 拉取代码后构建镜像：

```bash
git pull
docker build -t mortgage-app:latest .
```

4. 启动容器并挂载真实配置：

```bash
docker run -d --name mortgage-app \
  -p 5000:5000 \
  --restart unless-stopped \
  -e APP_CONFIG_PATH=/run/secrets/config.json \
  -v /opt/mortgage/config.prod.json:/run/secrets/config.json:ro \
  mortgage-app:latest
```

