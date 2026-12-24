# AI Memory Layer（拾忆）

> **以「主动式记忆与召回」为核心的个人 AI 知识层** — 让收藏不再沦为数字坟墓。
>
> `Intent-First Capture（端侧捕获 + 保存意图）→ Understand & Memory Graph（异步理解 + 自动建图）→ Knowledge Inbox（待消化流）→ Proactive Recall Engine（每日主动重现 + 混合检索）→ Action & Feedback Loop（个人价值闭环）`

[![Release](https://img.shields.io/badge/release-v0.5.0--spec005-2A5C52)](https://github.com/KAIWENLUO-Kevin/ai-memory-layer/releases/tag/v0.5.0-spec005)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](./LICENSE)
[![Python](https://img.shields.io/badge/Python-3.11%2B%20FastAPI-3776AB)](./backend)
[![Next.js](https://img.shields.io/badge/Next.js-16%20TypeScript-000000)](./web)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16%20%2B%20pgvector-336791)](./docker-compose.yml)
[![Chrome MV3](https://img.shields.io/badge/Chrome%20Extension-Manifest%20V3-4285F4)](./extension)
[![Tests](https://img.shields.io/badge/tests-253%20passed-22863a)](#eval-基线与自动化验证)

---

## 为什么做这个项目

大多数稍后阅读和收藏工具解决的是“存下来”，却没有解决 **“为什么存、什么时候再看、怎么按当初的意图找回来”** 。 **AI Memory Layer（拾忆）** 面向个人知识工作者设计了完整闭环：

1. **Intent-First 端侧捕获**：Chrome Manifest V3 插件在浏览器端直接抽取选区或已渲染正文（绕过国内平台服务端反爬风控），支持顺手记录一句「我为什么存它（`user_intent`）」；用户显式意图与 AI 产物严格分字段存储，AI 严禁覆写。
2. **Knowledge Inbox 轻消化流**：新收藏默认进入待消化收件箱，而不是沉入深层文件夹树；支持异步状态追踪与失败重试。
3. **可解释的每日主动重现（Today — 3 Memories Worth Revisiting）**：先通过零 LLM 成本的四因子确定性打分选出 Top-3 候选与真实关联锚点，再由受控 LLM 生成推荐理由，**经程序级白名单证据 ID 硬校验**，杜绝编造历史引用。
4. **混合语义检索（Ask Your Memory）**：结合 `pgvector` HNSW 稠密向量检索与 PostgreSQL `tsvector` + `pg_trgm` 双路稀疏检索（RRF 融合），即使忘了标题与术语，也能靠当初的保存意图模糊找回。
5. **5 种标准反馈闭环**：`open` / `snooze` / `done` / `not_useful` / `archive` 写入不可变事件日志，实时更新消费状态、复习时间与重现优先级。

---

## 系统架构与核心闭环

```mermaid
flowchart TB
    subgraph Clients["采集与交互端"]
        EXT["Chrome Extension (MV3)<br/>activeTab 端侧选区/正文抽取 + 保存意图<br/>Service Worker 防关窗断流"]
        WEB["Next.js 16 Web App (TS + TanStack Query)<br/>Today Recall / Knowledge Inbox / Hybrid Search / Detail & Graph"]
    end

    subgraph Backend["FastAPI 后端（10 个 /api/v1/* 端点）"]
        API["REST API + 精确白名单 CORS"]
        WORKER["无锁三阶段异步 Worker<br/>PG FOR UPDATE SKIP LOCKED + Lease Fencing<br/>清洗 → 理解/向量化 → 自动建图"]
        RECALL["Recall & Search Engine<br/>Hybrid Search (RRF) + 四因子重现排序<br/>白名单证据防幻觉校验 + 同日幂等缓存"]
        LLM["Model Abstraction Layer<br/>OpenAI-Compatible (Chat + Embedding)<br/>DeepSeek / OpenAI / Gemini / Ollama / Offline Fake"]
    end

    subgraph Storage["PostgreSQL 16 + pgvector（三层知识生命周期）"]
        RAW["原始证据层 (Append-Only)<br/>raw_captures"]
        MEM["结构化记忆层<br/>memory_items / memory_edges"]
        IDX["可重建派生索引层<br/>memory_chunks (HNSW vector + tsvector + pg_trgm)"]
        EVT["召回与反馈事件层 (Append-Only)<br/>recall_events / feedback_actions / ingestion_jobs"]
    end

    EXT -->|POST /api/v1/captures| API
    WEB -->|REST JSON| API
    API --> RAW
    API --> MEM
    API --> EVT
    API -.->|PG 任务表入队| WORKER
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

## 产品界面预览

<!-- 录制可选 1 分钟演示 GIF 后取消下方注释：
![AI Memory Layer Demo](./docs/assets/demo.gif)
-->

| Today · 每日主动重现（推荐理由 + 真实证据 + 5 反馈） | Hybrid Search · 混合语义检索（意图 + 片段高亮） |
| :---: | :---: |
| ![Today Proactive Recall](./docs/assets/today-recall.png) | ![Hybrid Search](./docs/assets/hybrid-search.png) |
| **Memory Detail & Memory Graph（意图/AI 分栏 + 双向关联）** | **Chrome MV3 插件（端侧抽取 + 保存意图）** |
| ![Memory Detail and Graph](./docs/assets/memory-detail-graph.png) | ![Chrome Extension Popup](./docs/assets/chrome-extension-popup.png) |

---

## 核心工程亮点

- **三层知识生命周期与意图隔离**：`raw_captures` 原始证据只增不改，`memory_items` 严格分离 `user_intent` 与 AI 摘要/要点/推测用途，`memory_chunks` 显式治理向量维度（`embedding_dim` 与 `vector_dims` 约束 + 启动校验），更换解析器或 Embedding 模型可无损重建索引。
- **零额外中间件的无锁异步 Worker**：不引入 Celery/Redis，基于 PostgreSQL `ingestion_jobs` + `SELECT ... FOR UPDATE SKIP LOCKED` 实现三阶段无锁消费（领取任务释放连接 → 事务外调用 LLM/Embedding → 回写时校验租约所有权 Fencing），支持内容 SHA-256 并发去重、5 分钟租约超时回收与指数退避重试。
- **确定性优先 + 防幻觉主动召回**：每日重现先以零 LLM 成本计算 `recency_affinity`、`forgetting_curve`、`intent_bonus` 与 `feedback_modifier` 综合分（硬排除 `archived` 与未到期 `snoozed`），再向 LLM 传入真实证据白名单；落盘前强校验返回的所有 UUID 必须属于白名单，越界或超时立即降级为确定性模板，确保**零编造引用**；同日自然复用缓存并实时剔除已处理条目。
- **Eval 先行与同题配对比较体系**：建立独立于业务代码的评测可信根（[`evals/`](./evals/README.md)）与隔离临时 Schema 运行器（`backend/app/evals/`），支持 6 项一票否决硬护栏检验与 Paired Bootstrap 同题配对比较，防止 Prompt 或检索改动造成静默回归。
- **AI 延迟隔离与跨视图缓存一致**：针对真实模型 7–10s Recall 延迟，Web 首页通过 TanStack Query 将 Today 与 Inbox 独立异步加载，差异化配置窗口聚焦刷新（插件保存后 5 秒内回切 Inbox 自动更新、绝不因聚焦误刷 LLM），配合 UTC 跨日键与 Search 原地缓存同步（反馈后零额外 Embedding 调用）。
- **最小权限与纵深安全边界**：Chrome MV3 仅声明 `activeTab`、`scripting`、`storage` 与回环 `host_permissions`（绝不申请 `<all_urls>`），Service Worker 独立校验发送方、固定 `/api/v1/captures` 路径、`redirect: "error"` 防重定向逃逸，并对 `source_url` 清洗凭据/Token 参数；FastAPI 精确白名单 CORS + `allow_credentials=False`；全站零 `dangerouslySetInnerHTML`/`innerHTML` 与外链协议校验。

---

## Eval 基线与自动化验证

### 1. 自动化测试全绿（共 253 项）

| 模块 | 检查命令 | 通过结果 |
| :--- | :--- | :--- |
| **Backend (`EMBEDDING_DIM=1536`)** | `ruff check . && ruff format --check . && EMBEDDING_DIM=1536 pytest` | **172 / 172 passed**（49 文件 lint/format 全绿） |
| **Backend (`EMBEDDING_DIM=8`)** | `EMBEDDING_DIM=8 pytest` | **172 / 172 passed**（验证多向量维度迁移与查询兼容） |
| **Web & Chrome Extension** | `npm run typecheck && npm run lint && npm run test && npm run build` | **81 / 81 passed**（Vitest 6 文件，含插件 `// @ts-check` 与 Next.js 5/5 路由构建） |

### 2. Eval 基准集实测（诚实注明小规模黄金样本量）

> **样本量与口径说明**：以下指标基于仓库内固定版本的受控黄金样本集（`dataset_sha256 = b303faa4...`：**30 条记忆样本** [26 retention + 4 adversarial/boundary]、**20 条检索查询** [17 正样本 + 3 负样本]、**8 个主动召回场景**），用于研发防回归与模型对比，**不代表大样本开放网页统计基准**。

| 评测套件 | 样本量 | 离线 Fake Provider 基线 | 真实模型基线（SiliconFlow：`DeepSeek-V3` + `BAAI/bge-m3` 1024 维） |
| :--- | :---: | :--- | :--- |
| **`understand`** | 30 条 | 4 项硬护栏全 `1.0000`；`concept_coverage = 0.6483`；P50 `11ms` | 意图保真 / 原始证据不可变 / 抗注入全 **`1.0000`** |
| **`search`** | 20 条（17 正 / 3 负） | `Recall@5 = 0.9706`，`MRR@5 = 0.9706`，`NegRej = 1.0000` | **`Recall@5 = 1.0000`**，**`MRR@5 = 1.0000`**，**`NegRej = 1.0000`**；P50 `553ms` / P95 `692ms` |
| **`recall`** | 8 场景（4 保留 / 4 边界） | 证据真实性 `1.0000`，禁推排除 `1.0000`，`Top-3 Hit = 1.0000` | **8/8 PASS**：证据真实性 **`1.0000`**，禁推排除 **`1.0000`**，**`Top-3 Hit = 1.0000`**；P50 `7.54s` / P95 `10.11s` |

*(注：PRD 中的跨站大样本正文抽取完整率 ≥95% 与 Capture API P95 <300ms 指标目前在开放大样本维度标注为「尚未充分验证」，详见 [`docs/PROGRESS.md`](./docs/PROGRESS.md)。)*

---

## 5 分钟本地快速启动

> **安全边界提示**：V1 定位为**本机个人使用（默认监听 `127.0.0.1`、无用户鉴权）**，请勿将默认配置直接暴露至公网。

### 前置依赖
- Python 3.11+、Node.js ≥ 20 LTS、Docker Desktop / Docker Compose

### 1. 配置环境变量并启动 PostgreSQL 16 (`pgvector`)
```bash
cp .env.example .env
# 默认 USE_FAKE_PROVIDERS=true，零 API Key 即可离线完整体验全部流程；
# 如需真实模型，可在 .env 中将 USE_FAKE_PROVIDERS 设为 false 并填入兼容 OpenAI 的 BASE_URL / API_KEY / MODEL 及对应 EMBEDDING_DIM。
docker compose up -d db
```

### 2. 初始化后端并启动 API 与异步 Worker
```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
alembic upgrade head

# 终端 1：启动 FastAPI（http://127.0.0.1:8000）
uvicorn app.main:app --host 127.0.0.1 --port 8000

# 终端 2：启动后台异步理解与建图 Worker
python -m app.workers.ingestion_worker
```

### 3. 启动 Next.js Web 主应用
```bash
# 终端 3（在仓库根目录）
npm --prefix web ci
npm --prefix web run dev
# 浏览器打开 http://127.0.0.1:3000
```

### 4. 加载 Chrome Manifest V3 端侧捕获插件
1. Chrome 地址栏打开 `chrome://extensions/` 并开启右上角 **开发者模式**；
2. 点击 **加载已解压的扩展程序**，选择本仓库下的 `extension/` 目录（零 `node_modules`，无需构建）；
3. 在插件设置中确认本地 API 为 `http://127.0.0.1:8000`、阅读页为 `http://127.0.0.1:3000`，在任意网页点击图标即可一键保存并记下「我为什么存它」。

### 5. 运行自动化测试与离线 Eval 套件（可选）
```bash
# 后端全量测试（172 项）与离线三套件 Eval
cd backend && source .venv/bin/activate
pytest -q
python -m app.evals.run --suite all --provider fake

# 前端与插件测试（81 项）
npm --prefix web run test
```

---

## 仓库结构与文档索引

```text
.
├── backend/              # FastAPI REST API、Alembic 迁移、无锁 Worker、混合检索、Recall Engine、Eval Harness
├── web/                  # Next.js 16 (App Router) + TypeScript + Tailwind CSS + TanStack Query 前端
├── extension/            # Chrome Manifest V3 端侧捕获插件（原生 ESM + @ts-check，可直接加载）
├── evals/                # 评测可信根：Golden Set（30 记忆 / 20 查询 / 8 召回场景）与 Rubric
├── docs/
│   ├── PRD.md            # V1 MVP 产品需求与 Anti-Goals
│   ├── ARCHITECTURE.md   # 系统架构、7 张 pgvector 表 Schema 与 10 个 API 契约
│   ├── DEV_FRAMEWORK.md  # 轻量 SDD + Eval 先行 + TDD + 分层审查双 Agent 协作手册
│   ├── PROGRESS.md       # 里程碑进度、决策日志、实测基线与已知限制
│   ├── specs/            # 竖切任务 Spec（001 ~ 005）
│   └── handoffs/         # 工程交付单与复验记录
├── REVIEW.md             # 风险分层代码审查契约
└── docker-compose.yml    # 本地 PostgreSQL 16 (pgvector)
```

---

## 当前版本与路线图

- **当前版本：`v0.5.0-spec005`（V1 MVP 已封版）**
  - 完成 M1–M5 全部五个里程碑，打通浏览器端侧捕获 → 异步理解与自动建图 → Inbox 消化 → 每日主动重现 → 混合语义检索 → 5 种反馈闭环。
- **下一阶段：`Spec 006`（V1.1 真实用户体验与检索/Prompt 质量打磨，Eval 先行）**
  - 快速录入弹窗切换模式保留草稿；
  - 缩短英文技术缩写（如 `HNSW`）的 `pg_trgm` 稀疏检索误召修复与搜索筛选状态一致性；
  - 中文笔记默认输出简体中文 AI 摘要/要点/标签/关联理由，保留原文限定条件并防止过度推断（附真实模型同题配对比较验证）；
  - 关联类型中文化与到期重现卡片「推迟已到期」提示。
- **V1.5 演进方向**：浏览器侧边栏实时上下文主动召回（`POST /api/v1/recall/contextual`）、MCP Server 外部 Agent 记忆接入、以及大样本跨站抽取评测基准库。

---

## License

本项目采用 [MIT License](./LICENSE) 开源。
