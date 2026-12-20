# ARCHITECTURE.md — AI Memory Layer 系统架构与数据契约

> **状态**：Confirmed（Phase 0 定稿）
> **技术栈**：Python 3.11+ (FastAPI) + Next.js (App Router, TypeScript) + PostgreSQL 16 (`pgvector`) + Chrome Extension (Manifest V3)
> **架构原则**：借鉴《深入理解 AI Agent》三层知识生命周期（**原始证据只增不改 → 结构化理解 → 派生索引可重建**）与 Anthropic「确定性 Pipeline 优先、LLM 用在刀刃上」原则。

---

## 1. 系统总体架构

```mermaid
flowchart TB
    subgraph Clients["采集与交互端"]
        EXT["Chrome Extension (MV3)<br/>端侧 DOM 抽取 + 保存意图"]
        WEB["Next.js Web App<br/>Today Resurface / Inbox / Search"]
    end

    subgraph Backend["Python FastAPI 后端"]
        API["REST API Layer<br/>/api/v1/*"]
        WORKER["Async Pipeline Worker<br/>清洗 / 摘要 / 意图分析 / Embedding / 关联发现"]
        RECALL["Recall Engine<br/>混合检索(RRF) + 每日重现排序 + 推荐理由生成"]
        LLM["Model Abstraction Layer<br/>OpenAI-Compatible Client (Chat + Embedding)"]
    end

    subgraph Storage["PostgreSQL 16 + pgvector"]
        RAW["原始证据层<br/>raw_captures (Append-Only)"]
        MEM["核心记忆层<br/>memory_items / memory_edges"]
        EVT["召回与反馈事件层<br/>recall_events / feedback_actions"]
        IDX["派生索引层<br/>memory_chunks (vector + tsvector)"]
    end

    EXT -->|POST /captures| API
    WEB -->|REST JSON| API
    API --> RAW
    API --> MEM
    API --> EVT
    API -.->|入队异步任务| WORKER
    WORKER --> LLM
    WORKER --> MEM
    WORKER --> IDX
    API --> RECALL
    RECALL --> IDX
    RECALL --> MEM
    RECALL --> EVT
    RECALL --> LLM
```

---

## 2. 关键工程决策与取舍

### 2.1 三层数据生命周期（防数据污染、支持随时重跑）
1. **原始证据层（`raw_captures` — 只增不改）**：保存客户端发来的原始标题、URL、完整原始正文/HTML、客户端来源与采集时间。即使未来更换解析器或 LLM，原始证据永不丢失。
2. **结构化记忆层（`memory_items` + `memory_edges`）**：
   - `user_intent`（用户显式保存意图）与 `ai_summary` / `ai_inferred_use_case` / `tags` **严格分字段存储**，AI 管线绝对禁止覆写 `user_intent`。
   - `consumption_status` 维护消费生命周期：`inbox` | `snoozed` | `done` | `archived`。
3. **派生索引层（`memory_chunks`）**：按段落/Token 切块存储 `embedding vector(D)` 与 PostgreSQL `tsvector` 全文索引，任何时候更换 Embedding 模型都可无损重建。

### 2.2 异步任务与状态机（轻量、零额外中间件依赖）
- V1 不引入重型 Celery/Kafka，先使用 **PostgreSQL 任务表（`ingestion_jobs`）+ `SELECT ... FOR UPDATE SKIP LOCKED` + FastAPI 独立 Worker 进程**。
- 优势：单数据库搞定事务一致性与任务持久化，支持幂等键（`idempotency_key`）、最大重试次数、指数退避与失败错误信息可观测。

### 2.3 模型无关抽象层（OpenAI-Compatible）
- 统一封装 `LLMProvider`（Chat Completion，支持 Structured Outputs / JSON Schema）和 `EmbeddingProvider` 接口。
- 默认通过标准 OpenAI-Compatible HTTP SDK 配置 `BASE_URL` / `API_KEY` / `MODEL_NAME`，通过 `.env` 无缝切换 OpenAI、DeepSeek、Gemini、Claude（兼容网关）或本地 Ollama。
- **Embedding 维度治理**：在配置和表元数据中显式记录 `embedding_model` 与 `embedding_dim`，避免切换模型导致向量空间混用。

### 2.4 混合检索与 Recall Engine 设计
1. **混合检索（Search）**：
   - 路 1：Dense Vector 相似度检索（`pgvector` cosine distance，覆盖 `memory_chunks` 与 `user_intent`）。
   - 路 2：Sparse 关键词检索（PostgreSQL `tsvector` / `pg_trgm`，对中文与代码符号友好）。
   - 融合：**RRF（Reciprocal Rank Fusion）** 合并排序，附带命中片段与收藏元数据返回。
2. **每日主动重现（Proactive Resurface）**：
   - **Step 1（确定性候选打分，零 LLM 成本）**：过滤掉 `archived` 与未到期 `snoozed` 条目，按多因子计算 `resurface_score`：
     - `recency_affinity`（与最近 3～7 天新收藏主题/向量的相似度）
     - `forgetting_curve`（距上次查看/收藏间隔，偏好 3 天～60 天内的“未消化高价值记忆”）
     - `intent_bonus`（用户显式填写了 `user_intent` 的条目加权）
     - `feedback_modifier`（历史 `not_useful` 降权，`snooze` 到期加权，`done` 降频）
   - **Step 2（受控 LLM 生成可解释理由）**：取 Top-3 候选及它们关联的近期记忆证据，让 LLM 生成 1～2 句推荐理由；**程序强制校验**理由中引用的记忆 ID 与时间必须来自输入上下文（防幻觉）。

---

## 3. 核心数据库 Schema（PostgreSQL 16 + pgvector）

> 以下为 V1 核心表契约，具体迁移使用 Alembic 管理。

### 3.1 `raw_captures`（原始证据表，Append-Only）
| 字段 | 类型 | 说明 |
| :--- | :--- | :--- |
| `id` | `UUID PK` | 捕获记录 ID |
| `source_type` | `VARCHAR(32)` | `chrome_ext` / `web_url` / `web_note` / `file_import` |
| `source_url` | `TEXT NULL` | 来源 URL |
| `raw_title` | `TEXT NULL` | 原始标题 |
| `raw_content` | `TEXT NOT NULL` | 端侧提取或导入的原始全文 |
| `content_hash` | `VARCHAR(64) NOT NULL` | SHA-256，用于内容去重 |
| `captured_at` | `TIMESTAMPTZ NOT NULL` | 捕获时间 |
| `metadata` | `JSONB` | 域名、作者、选区信息等 |

### 3.2 `memory_items`（核心记忆表）
| 字段 | 类型 | 说明 |
| :--- | :--- | :--- |
| `id` | `UUID PK` | 记忆主 ID |
| `raw_capture_id` | `UUID FK -> raw_captures.id` | 关联原始证据 |
| `title` | `TEXT NOT NULL` | 清洗后标题 |
| `canonical_url` | `TEXT NULL` | 规范化 URL |
| `cleaned_markdown` | `TEXT NOT NULL` | 清洗后的 Markdown 正文 |
| `user_intent` | `TEXT NULL` | **用户显式保存意图（AI 禁止覆写）** |
| `ai_summary` | `TEXT NULL` | AI 生成摘要 |
| `ai_key_points` | `JSONB` | 结构化要点数组 |
| `ai_inferred_use_case` | `TEXT NULL` | AI 推测的潜在用途 |
| `tags` | `TEXT[]` | 自动/手动标签（默认 ≤5） |
| `processing_status` | `VARCHAR(24)` | `pending` / `processing` / `ready` / `failed` |
| `consumption_status` | `VARCHAR(24)` | `inbox` / `snoozed` / `done` / `archived` |
| `resurface_score` | `DOUBLE PRECISION` | 缓存的召回优先级分 |
| `next_review_at` | `TIMESTAMPTZ NULL` | 下次可重现时间（Snooze/间隔重复） |
| `last_interacted_at` | `TIMESTAMPTZ NULL` | 最近一次交互时间 |
| `created_at` / `updated_at` | `TIMESTAMPTZ` | 时间戳 |

### 3.3 `memory_chunks`（派生索引表，可随时重建）
| 字段 | 类型 | 说明 |
| :--- | :--- | :--- |
| `id` | `UUID PK` | Chunk ID |
| `memory_id` | `UUID FK -> memory_items.id ON DELETE CASCADE` | 所属记忆 |
| `chunk_index` | `INT NOT NULL` | 块序号 |
| `chunk_text` | `TEXT NOT NULL` | 文本块内容 |
| `embedding` | `VECTOR(1536)` | 稠密向量（维度由配置驱动，默认 1536） |
| `embedding_model` | `VARCHAR(128)` | 生成该向量的模型名 |
| `embedding_dim` | `INT NOT NULL` | 向量维度（`CHECK (embedding_dim = vector_dims(embedding))`） |
| `tsv` | `TSVECTOR` | 全文检索索引列（M3 迁移 `002` 已补齐 `pg_trgm` GIN 索引与 `<=2000` 维 HNSW 向量索引） |

### 3.4 `memory_edges`（跨记忆关联图）
| 字段 | 类型 | 说明 |
| :--- | :--- | :--- |
| `id` | `UUID PK` | 边 ID |
| `source_memory_id` | `UUID FK -> memory_items.id ON DELETE CASCADE` | 起点记忆（`002` 迁移补齐防自环、合法类型与规范无向唯一索引） |
| `target_memory_id` | `UUID FK -> memory_items.id ON DELETE CASCADE` | 终点记忆 |
| `relation_type` | `VARCHAR(32)` | `related_topic` / `same_project` / `follow_up` / `contradicts` |
| `strength` | `DOUBLE PRECISION` | 关联强度 `0.0 ~ 1.0` |
| `reason` | `TEXT NOT NULL` | 简短关联理由 |
| `created_at` | `TIMESTAMPTZ` | 创建时间 |

### 3.5 `recall_events` & `feedback_actions`（召回与反馈事件表，Append-Only）
- **`recall_events`**：`id`, `memory_id` (`ON DELETE CASCADE`), `surface` (`daily_home` / `search` / `context_sidebar`), `reason_text`, `evidence_memory_ids UUID[]`, `rank_position` (`>=1`), `shown_at`（`003` 迁移补齐 CHECK 约束与 `(surface, shown_at)` 索引）。
- **`feedback_actions`**：`id`, `memory_id` (`ON DELETE CASCADE`), `recall_event_id NULL` (`ON DELETE SET NULL`), `action` (`open` / `snooze` / `done` / `not_useful` / `archive`), `snooze_until NULL`, `created_at`（`003` 迁移补齐枚举与 `snooze_until` 一致性 CHECK 及 `(memory_id, created_at)` 索引）。

### 3.6 `ingestion_jobs`（异步解析任务队列）
- `id`, `memory_id`, `job_type` (`understand` / `embed` / `link`), `status` (`queued` / `running` / `succeeded` / `failed`), `attempts`, `max_attempts`, `last_error`, `run_after`, `created_at`, `updated_at`。

---

## 4. 仓库目录规划（Monorepo）

```text
知识库app/
├── AGENTS.md                   # 项目宪法与双 Agent 分工入口
├── REVIEW.md                   # 分层审查契约（含路径级风险映射）
├── docker-compose.yml          # 本地 PostgreSQL 16 (pgvector)
├── docs/
│   ├── DEV_FRAMEWORK.md
│   ├── PROGRESS.md
│   ├── PRD.md
│   ├── ARCHITECTURE.md
│   ├── specs/                  # Agent A 下发的竖切 Spec（001-*.md ...）
│   └── handoffs/               # Agent B 提交的交付单（001-handoff.md ...）
├── evals/                      # Agent A 评测可信根（golden/ + rubrics/，Agent B 只读）
├── backend/                    # Python FastAPI + Alembic + Async Worker + Eval Harness
│   ├── app/
│   │   ├── core/               # 配置、数据库、日志
│   │   ├── models/             # SQLAlchemy 模型
│   │   ├── schemas/            # Pydantic API 契约
│   │   ├── services/           # Capture / Understand / Search / Recall / LLM
│   │   ├── workers/            # 异步任务消费进程（3 阶段无锁 + 租约 Fencing）
│   │   ├── evals/              # 评测运行器、指标器与同题配对比较器（Spec 002）
│   │   └── api/v1/             # REST 路由
│   ├── alembic/
│   └── tests/
├── web/                        # Next.js App Router 前端（M5 阶段创建）
└── extension/                  # Chrome Manifest V3 插件（M5 阶段创建）
```

---

## 5. V1 已实现 REST API 契约总览与 V1.5 预留
- **M1–M4 已实现的 10 个核心端点（供 M5 Web 与 Chrome 插件直接消费）**：
  - `GET /api/v1/health`：健康检查与数据库连通性
  - `POST /api/v1/captures`：端侧/Web 录入与去重入队（`202` / 去重 `200`）
  - `GET /api/v1/memories`：记忆列表（支持 `consumption_status`、`processing_status`、`limit`、`offset`）
  - `GET /api/v1/memories/{memory_id}`：记忆详情（含 `ingestion_job` 与双向 `related_memories`）
  - `POST /api/v1/memories/{memory_id}/retry`：失败记忆人工重试（`202` / 非失败 `409`）
  - `GET /api/v1/memories/{memory_id}/edges`：双向关联记忆图边查询
  - `POST /api/v1/search`：混合检索（pgvector + `tsvector` + `pg_trgm` + RRF + 关联边摘要）
  - `GET /api/v1/recall/daily`：每日主动重现（同日 UTC 幂等复用 + 实时过滤已处理条目 + `?refresh=true`）
  - `GET /api/v1/recall/events`：主动召回历史事件分页查询
  - `POST /api/v1/memories/{memory_id}/feedback`：5 种反馈动作闭环（`open` / `snooze` / `done` / `not_useful` / `archive`，`201`）
- **V1.5 演进预留**：未来接入 **Chrome 侧边栏上下文召回** 与 **MCP Server** 时，只需新增 `POST /api/v1/recall/contextual` 并复用 `/api/v1/search`，无需重写核心记忆层。
