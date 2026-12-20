# Spec 001: 后端基础骨架、核心 Schema、模型抽象层与异步捕获管线

- **所属里程碑**: M1
- **风险等级**: High（涉及核心数据库 Schema 迁移、LLM 模型抽象与配置边界 → 验收走 `Deep` 审查）
- **状态**: Done（Round 3/3 验收通过，Tag `v0.1.0-spec001`）
- **前置必读**: [AGENTS.md](../../AGENTS.md)、[REVIEW.md](../../REVIEW.md)、[docs/ARCHITECTURE.md](../ARCHITECTURE.md)

---

## 1. 目标与用户价值
搭建 AI Memory Layer 的后端工程骨架、PostgreSQL (`pgvector`) 全量核心表结构、模型无关的 OpenAI 兼容抽象层，并跑通 **「端侧文本/网页捕获 → 异步理解（摘要/标签/用途推测）→ 切块与向量落库」** 的第一条端到端数据管线，且保证用户的 `user_intent` 100% 原始保真。

---

## 2. 范围边界

### In Scope（本次必须完成）
1. **本地基础设施与工程配置**
   - 仓库根目录：`docker-compose.yml`（`pgvector/pgvector:pg16`、健康检查、端口与卷映射）、`.env.example`、`.gitignore`。
   - `backend/`：`pyproject.toml`（Python 3.11+、FastAPI、SQLAlchemy 2.0、Alembic、psycopg / pgvector、Pydantic v2、openai SDK、pytest、ruff）。
2. **核心数据库 Schema 与 Alembic 初始迁移**
   - 严格按 [docs/ARCHITECTURE.md](../ARCHITECTURE.md#3-核心数据库-schema-postgresql-16--pgvector) 创建全部 7 张核心表与必要索引：
     `raw_captures`、`memory_items`、`memory_chunks`（含 `vector` 与 `tsv` 列）、`memory_edges`、`recall_events`、`feedback_actions`、`ingestion_jobs`。
   - 迁移脚本必须启用 `CREATE EXTENSION IF NOT EXISTS vector;` 并支持可逆 `downgrade()`。
3. **模型无关抽象层（`backend/app/services/llm/`）**
   - 定义 `LLMProvider` 协议（`understand_memory(title, content, user_intent) -> UnderstandingResult`，结构化输出 `summary`, `key_points: list[str]`, `inferred_use_case: str`, `tags: list[str]` 且 `tags` 最多 5 个）与 `EmbeddingProvider` 协议（`embed_texts(texts: list[str]) -> EmbeddingResult`，返回向量与 `model_name`、`dim`）。
   - 实现 `OpenAICompatibleLLMProvider` & `OpenAICompatibleEmbeddingProvider`（通过 `.env` 配置 `LLM_BASE_URL` / `LLM_API_KEY` / `LLM_MODEL` 和 `EMBEDDING_BASE_URL` / `EMBEDDING_API_KEY` / `EMBEDDING_MODEL` / `EMBEDDING_DIM`，带显式超时与 JSON 校验兜底，**严禁在日志中打印 API Key**）。
   - 实现确定性的 `FakeLLMProvider` & `FakeEmbeddingProvider` 供测试与离线本地跑通使用。
4. **Capture & Memory REST API（`backend/app/api/v1/`）**
   - `GET /api/v1/health`：返回服务状态与 DB 连通性。
   - `POST /api/v1/captures`：
     - 入参：`source_type` (`chrome_ext` | `web_url` | `web_note` | `file_import`), `source_url?`, `raw_title?`, `raw_content`（非空）, `user_intent?`, `metadata?`。
     - 逻辑：计算 `content_hash`（SHA-256）。若已存在相同 `content_hash` 的 `raw_captures` 且关联未归档记忆，返回 `200 OK` 并标记 `deduplicated: true`（不重复入队，若本次补充了新的 `user_intent` 且原 `user_intent` 为空则可补填，否则不覆盖）；否则在同一事务中写入 `raw_captures`（只增不改）、`memory_items`（`processing_status="pending"`, `consumption_status="inbox"`, 原样保存 `user_intent`）与 `ingestion_jobs`（`job_type="understand"`, `status="queued"`），返回 `202 Accepted`（含 `memory_id`, `job_id`, `deduplicated: false`）。
   - `GET /api/v1/memories`：支持 `consumption_status`、`processing_status` 过滤及 `limit`/`offset` 分页，按 `created_at DESC` 返回。
   - `GET /api/v1/memories/{memory_id}`：返回单条记忆完整字段与最新 `ingestion_job` 状态；不存在返回 `404`。
   - `POST /api/v1/memories/{memory_id}/retry`：仅允许对 `processing_status == "failed"` 的记忆重新入队（否则返回 `409 Conflict`）。
5. **异步理解 Worker（`backend/app/workers/ingestion_worker.py`）**
   - 使用 PostgreSQL `SELECT ... FOR UPDATE SKIP LOCKED` 认领到期 `queued` 任务，拆出可单独测试的 `process_next_job(session, llm_provider, embedding_provider) -> bool` 与可独立运行的 CLI 入口 `python -m app.workers.ingestion_worker`。
   - 处理流程：文本基础清洗 → 调用 `LLMProvider` 生成理解结果 → **写入 `ai_summary` / `ai_key_points` / `ai_inferred_use_case` / `tags`（严禁修改 `user_intent` 与 `raw_captures`）** → 按段落/字符上限切分 `memory_chunks`（先清理旧 chunks 保证重跑幂等）→ 调用 `EmbeddingProvider` 写入 `embedding`、`embedding_model` 与 `tsv` → 标记 `memory_items.processing_status = "ready"` 与 `ingestion_jobs.status = "succeeded"`。
   - 失败与重试：捕获异常，记录 `last_error`（脱敏，不含密钥），`attempts += 1`；若 `attempts < max_attempts` 置回 `queued` 并设置指数退避 `run_after`；达到上限则同时标记 job `failed` 与 `memory_items.processing_status = "failed"`。

### Out of Scope（严禁顺手做）
- 严禁修改 `AGENTS.md`、`REVIEW.md`、`docs/PRD.md`、`docs/ARCHITECTURE.md`、`docs/PROGRESS.md`。
- 不做混合检索 API（留待 M3）、不做 `memory_edges` 自动关联生成（留待 M3）。
- 不做主动召回排序与反馈动作接口（留待 M4）。
- 不做 `web/` 前端与 `extension/` 浏览器插件（留待 M5）。
- 不做用户登录鉴权体系。

---

## 3. 验收标准（Acceptance Criteria）
- [ ] **AC1（Schema 与迁移）**：`alembic upgrade head` 与 `alembic downgrade base` 均可干净执行，7 张核心表及 `pgvector` 扩展完整建立。
- [ ] **AC2（捕获与去重）**：`POST /api/v1/captures` 对合法请求返回 `202`，对空 `raw_content` 返回 `422`，对相同内容重复提交正确去重并返回 `deduplicated: true`。
- [ ] **AC3（意图保真红线）**：端到端跑完 Capture → Worker 后，`memory_items.user_intent` 与提交值逐字一致，AI 管线未覆写 `user_intent`，`raw_captures` 记录保持只增不改。
- [ ] **AC4（异步理解与重试）**：Worker 成功处理后 `processing_status == "ready"`，`ai_summary` / `tags`(≤5) / `ai_inferred_use_case` 与 `memory_chunks`（含向量与 `tsv`）均正确落库；模拟 Provider 抛错时正确退避重试直至 `failed`，且 `POST /memories/{id}/retry` 可恢复处理。
- [ ] **AC5（离线可测与代码质量）**：所有自动化测试（使用 Fake Provider）在无外部 API Key 环境下通过 `pytest` 全部绿灯，`ruff check` 零报错。
- [ ] **AC6（Handoff 交付单）**：完成后将标准化交付单写入 `docs/handoffs/001-handoff.md`（模板见 [docs/DEV_FRAMEWORK.md](../DEV_FRAMEWORK.md#模板-2开发交付单agent-b--agent-a附在任务完成回复或写入-docshandoffs001-handoffmd)）。
