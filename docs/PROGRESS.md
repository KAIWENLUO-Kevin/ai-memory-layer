# PROGRESS.md — 项目进度与关键决策看板

> **维护者**：Agent A（产品与总负责人）
> **最后更新**：2026-12-20（Spec 005 Rev 2 已补强并提交至 `main`：纳入 AI 延迟隔离、TanStack Query 状态同步、精确 CORS 安全收紧、MV3 Service Worker 防断流与 P0/P1/P2 分级，待装完 Node.js 后交由 Agent B 在 `spec/005-web-and-extension` 开发）

---

## 1. 当前所处阶段与交接指针

- **当前分支与基线**：`main`（已合并 `Spec 001`、`Spec 002`、`Spec 003` 与 `Spec 004`，最新里程碑标签 **`v0.4.0-spec004`**，远端 `origin` = `https://github.com/KAIWENLUO-Kevin/ai-memory-layer.git`）
- **已完成里程碑**：
  - `Phase 0`（产品 PRD + 系统架构定稿）
  - `M1 / Spec 001`（后端基础骨架 + 7 张 pgvector 表 + 模型抽象层 + 异步捕获与三阶段无锁 Worker）→ Tag **`v0.1.0-spec001`**
  - `M2 / Spec 002`（`evals/` 评测可信根 + `backend/app/evals/` 运行器、指标器与同题配对比较器）→ Tag **`v0.2.0-spec002`**
  - `M3 / Spec 003`（`002` 迁移与 `pg_trgm`/HNSW/图与队列硬约束 + 上下文感知混合检索 RRF + Memory Graph 异步 `link` 管线 + `--suite search` 评测与配对比较 + 首次真实模型基线验证）→ Tag **`v0.3.0-spec003`**
  - `M4 / Spec 004`（`003` 迁移与 `recall_events`/`feedback_actions` 约束索引 + Proactive Recall Engine 多因子打分与防幻觉推荐理由 + 同日幂等缓存 + 5 种反馈动作闭环 + `--suite recall` 评测与配对比较 + 真实模型 `recall` 8/8 全满验证）→ Tag **`v0.4.0-spec004`**
- **下一步行动者**：**人类（先安装 Node.js ≥20 LTS）→ Agent B（开发工程师）**从最新 `main` 切出独立分支 **`spec/005-web-and-extension`**，严格按 [docs/specs/005-web-and-extension.md](./specs/005-web-and-extension.md) 实现 FastAPI 最小 CORS 白名单 + Next.js Web 主应用 + Chrome Manifest V3 端侧捕获插件，交付 `docs/handoffs/005-handoff.md` 给 Agent A 审查与端到端联调验收。

---

## 2. 已锁定的关键决策（Decision Log）

| 日期 | 决策项 | 结论 | 备注 |
| :--- | :--- | :--- | :--- |
| 2026-12-19 | 竞品对标与差异化定位 | 聚焦 **AI Memory Layer（保存意图 + 消化收件箱 + 主动召回 + 反馈闭环）**，V1 砍掉团队协作与重型富文本编辑 | [omnibox_teardown_report.md](../omnibox_teardown_report.md) |
| 2026-12-20 | 开发框架与协作模式 | **轻量 SDD + Eval 先行 + TDD + Anthropic 分层审查**；双 Agent 分离（Agent A 负责产品/架构/验收，Agent B 负责开发），文件交接 + A 输出复制提示词给 B | [AGENTS.md](../AGENTS.md)、[DEV_FRAMEWORK.md](./DEV_FRAMEWORK.md) |
| 2026-12-20 | 架构路线 | **路线 B：原生 Recall 架构**（从零设计 7 张核心表，内置 `user_intent` / `memory_edges` / `recall_events` / `feedback_actions`） | [ARCHITECTURE.md](./ARCHITECTURE.md) |
| 2026-12-20 | MVP 首发形态 | **Web 主应用（Inbox + 每日主动召回 + 语义搜索）+ 轻量 Chrome 插件（端侧捕获 + 保存意图）** | [PRD.md](./PRD.md) |
| 2026-12-20 | 技术栈 | **Python 3.11+ (FastAPI) + Next.js (TS) + PostgreSQL 16 (`pgvector`) + Chrome Extension (MV3)** | 本机 Python 3.12 + Docker 已通；Node 待 M5 前装 |
| 2026-12-20 | 模型接入策略 | **模型无关的 OpenAI 兼容抽象层**（支持自由切换 DeepSeek / OpenAI / Gemini / Claude / 本地 Ollama） | [ARCHITECTURE.md](./ARCHITECTURE.md) |
| 2026-12-20 | Git 版本管理规范 | **单主干 `main` + 自 Spec 002 起按 `spec/NNN-<name>` 切独立分支（B 严禁直推 `main`）+ Prompt 与 Eval 同库追踪 + 里程碑打 Tag** | [AGENTS.md](../AGENTS.md)、[DEV_FRAMEWORK.md](./DEV_FRAMEWORK.md) |
| 2026-12-20 | Eval 可信根隔离策略 | **`evals/`（Golden Set + Rubric）归 Agent A 独占维护，Agent B 严禁修改**；评测运行器与配对比较器实现在 `backend/app/evals/`，CLI 禁止 `--output` 写入 `evals/` | [evals/README.md](../evals/README.md) |
| 2026-12-20 | 远端私有仓库 | 已关联 GitHub 私有仓库 `origin`：`https://github.com/KAIWENLUO-Kevin/ai-memory-layer.git` | `.gitignore` 已加固覆盖 `.env`/私钥/DB 转储/日志 |
| 2026-12-20 | M3 中文检索与向量索引选型 | **PostgreSQL 原生 `pg_trgm`（GIN `gin_trgm_ops`）+ 现有 `tsvector('simple')` 双路稀疏 + `embedding_dim <= 2000` 建 HNSW 索引** | 零额外 Docker 镜像依赖，同时在 `002` 迁移收紧 `memory_edges` 与 `ingestion_jobs` 约束 |
| 2026-12-20 | M3 模型联调与收口策略 | **开发/单测保持 Fake Provider 离线可复现；M3 验收时由人类提供真实 API Key 跑首次真实基线**；一并收口 Spec 002 遗留 3 项 Minor 并扩展 `compare.py --suite search` | [003-hybrid-search-and-graph.md](./specs/003-hybrid-search-and-graph.md) |
| 2026-12-20 | M4 每日重现缓存与收口策略 | **`GET /api/v1/recall/daily` 同日幂等复用（实时剔除已处理条目）+ `?refresh=true` 强制刷新**；顺手收口 `LLM_TIMEOUT_SECONDS` 可配（默认 60s）与 `evals/understand.py` 瞬时重试；沿用离线开发 + 验收阶段真实模型全三套件联调 | [004-proactive-recall.md](./specs/004-proactive-recall.md) |
| 2026-12-20 | 真实模型联调基线配置 | **SiliconFlow OpenAI-Compatible（`deepseek-ai/DeepSeek-V3` + `BAAI/bge-m3` 1024 维 + `SEARCH_MIN_DENSE_SIMILARITY=0.50` + `LLM_TIMEOUT_SECONDS=60.0`）** | 仅存本地 `.env`（严禁入库）；M3 `search` 与 M4 `recall` 真实基线均达 `1.0000` |
| 2026-12-20 | M5 前端、插件、CORS 与测试补强定稿 | **Next.js App Router + TS + Tailwind + CSS Variables Design Tokens + TanStack Query + `lucide-react`；极简沉静阅读风 + 差异化页面密度 + 四类 AI/意图信息隔离 + Today/Inbox 独立异步加载；FastAPI CORS 默认仅放行 `localhost/127.0.0.1:3000`（不放宽任意扩展正则），插件用回环 `host_permissions` + 30 行 MV3 Service Worker 防关窗断流 + 原生 ESM/`// @ts-check`；Vitest + RTL + 人工真实浏览器 E2E 清单（Playwright 自动化延后至可选 `Spec 006`）** | [005-web-and-extension.md](./specs/005-web-and-extension.md) Rev 2；`extension/` 零 `node_modules` 可直接 Load Unpacked |

---

## 3. 里程碑、Spec 与 Git Tag 追踪

| Spec ID | 名称 | 状态 | 负责人 | 审查轮次 | Git Tag | 交付与备注 |
| :--- | :--- | :--- | :--- | :---: | :---: | :--- |
| `000` | Phase 0: PRD & ARCHITECTURE 定稿 | `Done` | Agent A | - | - | [PRD.md](./PRD.md)、[ARCHITECTURE.md](./ARCHITECTURE.md) |
| `001` | M1: 后端骨架、7 表 Schema、模型抽象层与异步捕获管线 | `Done` | Agent B → A | 3 / 3 | `v0.1.0-spec001` | [001-spec](./specs/001-foundation-and-capture.md) / [001-handoff](./handoffs/001-handoff.md)；29/29 tests |
| `002` | M2: Eval 基准集可信根、离线评测 Harness 与配对比较器 | `Done` | Agent A + B → A | 1 / 3 | `v0.2.0-spec002` | [002-spec](./specs/002-eval-harness.md) / [002-handoff](./handoffs/002-handoff.md)；84/84 tests |
| `003` | M3: 混合检索（RRF）与 Memory Graph 自动关联 | `Done` | Agent B → A | 2 / 3 | `v0.3.0-spec003` | [003-spec](./specs/003-hybrid-search-and-graph.md) / [003-handoff](./handoffs/003-handoff.md)；123/123 tests；真实模型 `Recall@5 = 1.0000` |
| `004` | M4: Proactive Recall Engine 与 5 种反馈动作闭环 | `Done` | Agent B → A | 2 / 3 | `v0.4.0-spec004` | [004-spec](./specs/004-proactive-recall.md) / [004-handoff](./handoffs/004-handoff.md)；151/151 tests；真实模型 `recall` 8/8 三指标全 `1.0000` |
| `005` | M5: Next.js Web 主应用 + Chrome 端侧捕获插件 | `Ready for Dev` | Agent B (`spec/005-web-and-extension`) → A | 0 / 3 | - | [005-spec](./specs/005-web-and-extension.md)；High 风险（CORS + `extension/manifest.json`） |

---

## 4. 最新 Eval 基线结论（M4 / `v0.4.0-spec004`）

- **数据集版本指纹**：`dataset_sha256 = b303faa421fdf7a00915d1a797b404ec0b548c6be245af5f9bb721763840de1a`
  - 包含：30 条记忆样本（26 retention + 4 boundary/adversarial）、20 条检索查询（17 正样本 + 3 负样本）、8 个主动召回场景（4 retention + 4 boundary）、1 份自包含 Rubric。
- **离线 Fake Provider 基线（`FakeLLMProvider` + `fake-v1`）**：
  - 全量测试：**151 / 151 passed**（`EMBEDDING_DIM=1536` 与 `EMBEDDING_DIM=8` 两组均绿灯，`ruff` 47 文件全绿，隔离临时 Schema 残留 `0`）。
  - `understand`（30 条）：4 项一票否决硬护栏全为 **`1.0000`**，`concept_coverage = 0.6483`（`retention = 0.6115`，`boundary = 0.8875`），P50 `10.98ms` / P95 `13.77ms`。
  - `search`（20 条）：`status = completed`，17 正例 `Recall@5 = 0.9706`、`MRR@5 = 0.9706`，3 负例 `negative_rejection_rate = 1.0000`，P50 `5.91ms` / P95 `9.66ms`。
  - `recall`（8 场景）：`status = completed`，**`evidence_grounding_rate = 1.0000`、`forbidden_exclusion_rate = 1.0000`、`top3_hit_rate = 1.0000`**，P50 `6.22ms` / P95 `9.58ms`。
- **真实模型基线（SiliconFlow：`deepseek-ai/DeepSeek-V3` + `BAAI/bge-m3` 1024 维）**：
  - `recall`（8 场景，`run_id = 7705246b-06aa-4a79-b1aa-b27b85c8cbae`）：**8/8 PASS**，**`evidence_grounding_rate = 1.0000`、`forbidden_exclusion_rate = 1.0000`、`top3_hit_rate = 1.0000`**（远超 V1 `>= 0.75`），P50 `7.54s` / P95 `10.11s`（`rec-008` 空集 `2.49ms` 零 LLM 调用）。
  - `search`（20 条，M3 实测 + `SEARCH_MIN_DENSE_SIMILARITY=0.50` 校准）：17 正例 **`Recall@5 = 1.0000`、`MRR@5 = 1.0000`**（P50 `553ms` / P95 `692ms`），3 负例 `NegRej = 1.0000`。
  - `understand`（30 条，M3 实测；M4 已补 `LLM_TIMEOUT_SECONDS=60.0` + 瞬时超时重试）：意图保真 / 原始证据不可变 / 抗注入全 `1.0000`。
  - Memory Graph `link` 实测（`mem-001/002/004` + 无关 `mem-026`）：同簇准确建立双向一致边，无关记忆 `[]` 零误连。

---

## 5. 下一步待办事项（Next Actions）

1. **本机 Node.js 安装（人类操作）**：通过 `brew install node@22` 安装 Node.js ≥20 LTS 与 `npm`/`npx`（可选顺手运行 `npx skills add obra/superpowers -g -y`）。
2. **Agent B 独立分支开发 Spec 005（`spec/005-web-and-extension`）**：按 [docs/specs/005-web-and-extension.md](./specs/005-web-and-extension.md) 完成后端最小白名单 CORS、Next.js Web 主应用、Chrome Manifest V3 插件及全量自动化测试，提交 `docs/handoffs/005-handoff.md`。
3. **Agent A Deep 审查与端到端联调验收**：按 `code-review-playbook` 走 `High` / `Deep` 三视角审查（重点把关 CORS 白名单、`extension/manifest.json` 权限边界、XSS 防护与 `FeedbackRequest` 契约），在本地跑通浏览器一键收藏 → 后台异步理解与建图 → Web 首页主动重现、消化、搜索与反馈闭环后，合并回 `main` 并打 **`v0.5.0-spec005`** 标签完成 V1 MVP！

---

## 6. 给下一位 Agent A 的隐性风险、未决问题与遗留清单（重要备注）

### 6.1 M5 前端与插件开发注意点（来自 M4 Deep 审查与端到端联调准备）
1. **`FeedbackRequest` 显式 `null` 约束**：`POST /api/v1/memories/{id}/feedback` 对 `snooze_days` / `snooze_until` 使用 `model_fields_set` 严格校验——前端构造 JSON 请求体时，**未使用的字段必须省略（不要传 `snooze_days: null` 或 `snooze_until: null`）**，避免触发 `422`；且 `snooze_until` 必须严格落在 `(now, now + 365 days]` 内。
2. **后端联调启动前提**：10 个 `/api/v1/*` 接口已全部实现（清单见 [ARCHITECTURE.md](./ARCHITECTURE.md) §5）；进入 M5 联调真实后端时，需注意：① 在 FastAPI 补最小白名单 CORS（允许本地 Next.js `http://localhost:3000` 与 Chrome Extension）；② 若本地开发库之前曾以 `EMBEDDING_DIM=1536` 迁移过而当前 `.env` 为 `1024`（`BAAI/bge-m3`），启动 Worker 前需对齐主库迁移维度（`verify_embedding_dim` 会主动保护报错）；③ 本地需同时运行 `uvicorn app.main:app` 与 `python -m app.workers.ingestion_worker`。
3. **V1.5 性能演进备忘**：`ranking.py` 目前对候选与近期锚点做小规模全量 chunk 自连接（个人知识库数百条级约 ~6ms 极快）；若未来单用户收藏超过 2,000+ 条，可在 V1.5 改为按近期锚点截断 Top-20 并走 HNSW KNN 召回。

### 6.2 已清零的历史遗留
- M1 4 项架构备忘、M2 3 项 Minor、M3 真实联调沉淀的 2 项改进（`LLM_TIMEOUT_SECONDS=60.0` 可配、`evals/understand.py` 瞬时超时有界重试）均已全部收口清零。

### 6.3 协作与运行环境备忘
- **开发交付工作流**：每次给 Agent B 派发 Spec 或打回修复，都要在对话中附带一段**完整可复制的提示词**，强调从最新 `main` 切出 `spec/NNN-<name>` 分支、严禁直推 `main`、严禁修改受保护文档和 `evals/`。
- **本机环境**：Python 3.12 (`backend/.venv`)、Docker (`pgvector/pgvector:pg16`) 与本地 `.env`（SiliconFlow `DeepSeek-V3` + `BAAI/bge-m3` 1024 维 + `SEARCH_MIN_DENSE_SIMILARITY=0.50`）均已实测通过；进入 M5 前需安装 `node`/`npx`。根目录未追踪的 `reusable_ai_product_workflow.md` 为用户自留文件，切勿误删或误提交。
- **代码审查 Skill**：全局已安装 `code-review-playbook`（`/Users/kaiwen/.gemini/config/skills/code-review-playbook/SKILL.md`），M5 涉及 `web/src/**`、`extension/src/**`（`Medium` / `Standard`；若触及 CORS/权限边界按 `High` / `Deep` 审查）。
