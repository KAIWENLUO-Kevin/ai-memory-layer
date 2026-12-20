# Handoff 001: 后端基础骨架、核心 Schema、模型抽象层与异步捕获管线（Round 1/3）

- **对应 Spec**: `docs/specs/001-foundation-and-capture.md`，M1，High，交 Agent A 做 Deep 审查。
- **Git 范围**: 本地 `main` 从根提交 `2491f69` 至 `67b4884`（含首尾，共 6 个实现与测试提交），本交付单单独提交。可用 `git log --reverse --stat 67b4884` 查看。初始目录无 Git 仓库，已在项目根初始化。已有契约、规划和调研文件保持原样，未纳入提交，未推送到远端。
- **改动文件清单**:
  - `docker-compose.yml`、`.env.example`、`.gitignore` — PostgreSQL 16 + pgvector、回环端口、持久卷、健康检查、本地配置和凭证排除规则。
  - `backend/pyproject.toml` — Python 3.11+、应用依赖、测试和 Ruff 配置。
  - `backend/alembic.ini`、`backend/alembic/{README,env.py,script.py.mako,versions/001_foundation.py}` — 迁移环境、模板、扩展、七张表、约束及索引。
  - `backend/app/core/{config,db}.py`、`backend/app/models/__init__.py` — 根目录 .env、会话、SQL 参数隐藏及 ORM 映射。
  - `backend/app/services/llm/__init__.py` — 协议、结果校验、确定性 Fake 和 OpenAI 兼容实现。SDK 超时 30 秒，重试由 Worker 管理。
  - `backend/app/main.py`、`backend/app/api/v1/routes.py`、`backend/app/schemas/capture.py`、`backend/app/services/capture.py` — 健康检查、事务捕获、去重、列表、详情与失败任务重试。
  - `backend/app/workers/ingestion_worker.py` — 独立进程、抢占任务、基础清洗、理解、分块、向量与全文索引写入、失败回滚及退避。
  - `backend/app/__init__.py` 和 `backend/app/{api,api/v1,core,schemas,services,workers}/__init__.py` — Python 包入口。
  - `backend/tests/{conftest,test_schema,test_api,test_providers,test_worker}.py` — 每个数据库用例使用独立临时 Schema，覆盖迁移、API、Provider、Worker 及故障路径。
  - `docs/handoffs/001-handoff.md` — 本交付单。
- **验收标准自查**:
  - [x] AC1 — 在新建的 PostgreSQL 16.16 / pgvector 1.0.0 容器执行升级、降级、再升级。降级后仅余 `alembic_version` 表，再升级至 `001 (head)`。测试核对七张表、扩展、向量维度和 TSVECTOR 列。`alembic check` 无差异。
  - [x] AC2 — 合法请求返回 202，空串、纯空白和 null 返回 422。四个并发相同请求返回一个 202、三个 200，共用同一 job。验证空意图补填、非空不覆盖、归档后可重建，以及入队失败时三张表均不留记录。
  - [x] AC3 — 使用含中文、emoji、首尾空白、制表符和 CRLF 的意图，逐字比对 API 和数据库。重复处理后核对整行原始证据、SHA-256 和元数据，未发生变更。
  - [x] AC4 — 核对 ready/succeeded、摘要、要点、用途、标签、分块、向量模型与维度、tsv。验证跳过锁定行、重复处理幂等、写入失败恢复旧块、异常脱敏、两次退避和第三次失败。手动重试创建新任务并成功，原失败记录保留，非失败请求返回 409。
  - [x] AC5 — 清除模型密钥环境变量并使用 Fake Provider。适配器测试使用本地模拟 SDK 响应。两组配置各 17 项通过，Ruff 零报错。
  - [x] AC6 — 已按模板 2 填写本文件。
- **本地检查结果**:
  - Lint / Typecheck: `ruff check`、`ruff format --check`、`git diff --check` 通过。Spec 未指定独立静态类型检查，未运行。
  - Unit / Integration Tests: Python 3.12.16 下，`pytest -q` 17 passed，`EMBEDDING_DIM=8 pytest -q` 17 passed。无跳过、无警告。独立启动 `python -m app.workers.ingestion_worker` 后，合成捕获从 202 转为 ready/succeeded。
  - Eval（如适用）: 当前仓库尚无 Golden Set 或评测脚本，Spec 002 待建。未进行真实模型质量对比或外部服务联调。
- **偏离 Spec 或风险提示**:
  - 未扩展其他里程碑功能。默认使用 Fake。接入兼容服务需配置两组 URL、密钥、模型和维度，并设 `USE_FAKE_PROVIDERS=false`。聊天接口需支持 JSON 对象输出。默认向量维度为 1536，已建库后改变维度需要迁移并重建派生索引。
  - 降级移除七张业务表，保留数据库级 vector 扩展，避免删除其他 Schema 共用的扩展。原始证据只增不改由当前应用写入路径保证，未限制数据库管理员直接写入。
  - Worker 持有行锁直至事务完成，外部调用期间也占用数据库连接。其他消费者跳过该任务，进程退出时事务回滚，可重新认领。处理中间态在事务外不可见。错误只保留阶段与分类，避免持久化异常原文。
  - 本轮专用 Compose 容器、网络和临时卷已清理。保留项目虚拟环境。未修改受保护文档和 Eval 基准。

## Agent A 本地复验

在项目根执行。以下降级步骤会删除业务表，请只针对空白验收库执行，确认本地 55432 端口可用。命令显式指定本地数据库并使用 Compose 的示例默认值。

```bash
export POSTGRES_PORT=55432 POSTGRES_PASSWORD=memory_local
export DATABASE_URL=postgresql+psycopg://memory:memory_local@127.0.0.1:55432/memory
export USE_FAKE_PROVIDERS=true EMBEDDING_DIM=1536
unset OPENAI_API_KEY LLM_API_KEY EMBEDDING_API_KEY
docker compose -p memory001check up -d --wait db
cd backend
# 已有 .venv 可直接激活。新环境先执行 uv venv --python 3.12
source .venv/bin/activate
uv pip install -r pyproject.toml --extra dev
ruff check
ruff format --check
alembic upgrade head
alembic downgrade base
alembic upgrade head
alembic check
pytest -q
EMBEDDING_DIM=8 pytest -q
```

如需手工联调，在相同环境的两个终端中分别执行 `uvicorn app.main:app` 与 `python -m app.workers.ingestion_worker`。接口文档位于 `http://127.0.0.1:8000/docs`。
