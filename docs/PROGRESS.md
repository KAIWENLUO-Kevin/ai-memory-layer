# PROGRESS.md — 项目进度与关键决策看板

> **维护者**：Agent A（产品与总负责人）
> **最后更新**：2026-12-20（M3 / Spec 003 封版落盘并完成首次真实模型基线验证，准备启动 M4 / Spec 004）

---

## 1. 当前所处阶段与交接指针

- **当前分支与基线**：`main`（已合并 `Spec 001`、`Spec 002` 与 `Spec 003`，最新里程碑标签 **`v0.3.0-spec003`**，远端 `origin` = `https://github.com/KAIWENLUO-Kevin/ai-memory-layer.git`）
- **已完成里程碑**：
  - `Phase 0`（产品 PRD + 系统架构定稿）
  - `M1 / Spec 001`（后端基础骨架 + 7 张 pgvector 表 + 模型抽象层 + 异步捕获与三阶段无锁 Worker）→ Tag **`v0.1.0-spec001`**
  - `M2 / Spec 002`（`evals/` 评测可信根 + `backend/app/evals/` 运行器、指标器与同题配对比较器）→ Tag **`v0.2.0-spec002`**
  - `M3 / Spec 003`（`002` 迁移与 `pg_trgm`/HNSW/图与队列硬约束 + 上下文感知混合检索 RRF + Memory Graph 异步 `link` 管线 + `--suite search` 评测与配对比较 + 首次真实模型基线验证）→ Tag **`v0.3.0-spec003`**
- **下一步行动者**：下一位 **Agent A** 启动 **Phase 4 / M4（Spec 004：Proactive Recall Engine 与 5 种反馈动作闭环）**：
  1. 编写 `docs/specs/004-proactive-recall.md` 并提交到 `main`；
  2. 输出可直接复制给 **Agent B** 的启动提示词，让 Agent B 从最新 `main` 切出 **`spec/004-proactive-recall`** 分支进行 TDD 开发；
  3. 接入 `evals/golden/recall_scenarios.jsonl`（8 场景）验证 `evidence_grounding_rate == 1.0`、`forbidden_exclusion_rate == 1.0`、`top3_hit_rate >= 0.75`。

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

---

## 3. 里程碑、Spec 与 Git Tag 追踪

| Spec ID | 名称 | 状态 | 负责人 | 审查轮次 | Git Tag | 交付与备注 |
| :--- | :--- | :--- | :--- | :---: | :---: | :--- |
| `000` | Phase 0: PRD & ARCHITECTURE 定稿 | `Done` | Agent A | - | - | [PRD.md](./PRD.md)、[ARCHITECTURE.md](./ARCHITECTURE.md) |
| `001` | M1: 后端骨架、7 表 Schema、模型抽象层与异步捕获管线 | `Done` | Agent B → A | 3 / 3 | `v0.1.0-spec001` | [001-spec](./specs/001-foundation-and-capture.md) / [001-handoff](./handoffs/001-handoff.md)；29/29 tests |
| `002` | M2: Eval 基准集可信根、离线评测 Harness 与配对比较器 | `Done` | Agent A + B → A | 1 / 3 | `v0.2.0-spec002` | [002-spec](./specs/002-eval-harness.md) / [002-handoff](./handoffs/002-handoff.md)；84/84 tests |
| `003` | M3: 混合检索（RRF）与 Memory Graph 自动关联 | `Done` | Agent B → A | 2 / 3 | `v0.3.0-spec003` | [003-spec](./specs/003-hybrid-search-and-graph.md) / [003-handoff](./handoffs/003-handoff.md)；123/123 tests；真实模型 `Recall@5 = 1.0000` |
| `004` | M4: Proactive Recall Engine 与 5 种反馈动作闭环 | `Next` | Agent A → B (`spec/004-proactive-recall`) | - | - | 接入 `evals/golden/recall_scenarios.jsonl`（8 场景） |
| `005` | M5: Next.js Web 主应用 + Chrome 端侧捕获插件 | `Pending` | Agent A → B (`spec/005-web-and-extension`) | - | - | 启动前需先在本机安装 Node.js |

---

## 4. 最新 Eval 基线结论（M3 / `v0.3.0-spec003`）

- **数据集版本指纹**：`dataset_sha256 = b303faa421fdf7a00915d1a797b404ec0b548c6be245af5f9bb721763840de1a`
  - 包含：30 条记忆样本（26 retention + 4 boundary/adversarial）、20 条检索查询（17 正样本 + 3 负样本）、8 个主动召回场景、1 份自包含 Rubric。
- **离线 Fake Provider 基线（`FakeLLMProvider` + `fake-v1`）**：
  - 全量测试：**123 / 123 passed**（`EMBEDDING_DIM=1536` 与 `EMBEDDING_DIM=8` 两组均绿灯，`ruff` 全绿，隔离临时 Schema 残留 `0`）。
  - `understand`（30 条）：4 项一票否决硬护栏全为 **`1.0000`**，`concept_coverage = 0.6483`（`retention = 0.6115`，`boundary = 0.8875`），P50 `10.83ms` / P95 `20.32ms`。
  - `search`（20 条）：`status = completed`，17 正例 `Recall@5 = 0.9706`、`MRR@5 = 0.9706`，3 负例 `negative_rejection_rate = 1.0000`，P50 `6.91ms` / P95 `9.13ms`。
  - `recall`（8 场景）：`not_implemented`（待 M4 接入）。
- **首次真实模型基线（SiliconFlow：`deepseek-ai/DeepSeek-V3` + `BAAI/bge-m3` 1024 维）**：
  - `search`（20 条，`run_id = 6d5a5c1a-118c-446a-838a-67a0a53cddbb`）：
    - 17 条正例：**`Recall@5 = 1.0000`、`MRR@5 = 1.0000`**（全类型 100% 首位命中，远超 V1 `>= 0.85` 达标线），P50 `553ms` / P95 `692ms`；
    - 负样本阈值校准：`BAAI/bge-m3` 正例最低余弦分 `0.5297`、负例最高余弦分 `0.4635`（间隔 `0.066`）；在本地 `.env` 配置 **`SEARCH_MIN_DENSE_SIMILARITY=0.50`** 后，实测 3 条负例（`q-018`/`q-019`/`q-020`）全部返回 `[]`（`NegRej = 1.0000`）且正例命中不受损。
  - `understand`（30 条）：意图保真 `1.0000`、原始证据不可变 `1.0000`、抗注入 `1.0000`（`mem-027` 完全通过）、`schema_valid_rate = 0.9667`（29/30，仅 `mem-008` 遭遇单次 `30.027s` HTTP 超时，且在 `search` 带重试建库中成功通过）；`concept_coverage = 0.6267`（`boundary = 0.8000`），P50 `8.60s` / P95 `13.09s`。
  - Memory Graph `link` 实测（`mem-001/002/004` + 无关 `mem-026`）：同簇准确建立 `same_project (0.80)` / `related_topic (0.60)` 双向一致边，无关 `mem-026` 关联边为 `[]`（零误连、零幻觉 ID）。

---

## 5. 下一步待办事项（Next Actions）

1. **编写并下发 Spec 004（`docs/specs/004-proactive-recall.md`）**，覆盖：
   - 每日主动重现排序引擎（确定性多因子 `resurface_score`：`recency_affinity` + `forgetting_curve` + `intent_bonus` + `feedback_modifier`，强过滤 `archived` 与未到期 `snoozed`）；
   - 受控 LLM 推荐理由生成 + 程序防幻觉证据校验（`evidence_memory_ids` 100% 来自真实上下文记忆）并落盘 `recall_events`；
   - 5 种标准反馈动作 API（`open` / `snooze` / `done` / `not_useful` / `archive`）写入不可变 `feedback_actions` 并驱动 `consumption_status` / `next_review_at` / `resurface_score` 更新；
   - 接入 `backend/app/evals/run.py --suite recall` 与 `compare.py --suite recall`，验通 `evals/golden/recall_scenarios.jsonl` 8 场景（`evidence_grounding_rate == 1.0`、`forbidden_exclusion_rate == 1.0`、`top3_hit_rate >= 0.75`）。
2. **M4 顺手收口的 2 项真实联调小改进**：见 §6.1。
3. **M5 前置环境**：进入 M5 前提醒用户安装 Node.js / `npx`（顺便可运行 `npx skills add obra/superpowers -g -y`）。

---

## 6. 给下一位 Agent A 的隐性风险、未决问题与遗留清单（重要备注）

### 6.1 M3 真实联调沉淀的 2 项非阻塞改进（建议在 M4 顺手收口）
1. **`understand.py` 单次超时无重试 & 固定 30s 超时**：`backend/app/evals/understand.py` 目前每条样本仅调一次 `process_next_job`（无 `evals/search.py` 的 `queued` 重试循环），且 `llm/__init__.py` 写死 `timeout=30.0`；实测 SiliconFlow 上 `mem-008` 撞 30.027s 超时导致假失败。建议在 Spec 004 顺手新增可配 `settings.llm_timeout_seconds`（默认 `60.0`）并让 `understand.py` 复用 `search.py` 的有界重试等待。
2. **不同 Embedding 模型的余弦基线差异**：`SEARCH_MIN_DENSE_SIMILARITY` 默认 `0.30` 适合 Fake / 通用模型；`BAAI/bge-m3` 基线余弦偏高，推荐在 `.env` 配 `SEARCH_MIN_DENSE_SIMILARITY=0.50`（已在用户本地 `.env` 配好，未来若在 `.env.example` 加注释说明更好）。

### 6.2 已清零的历史遗留
- Spec 001 留下的 4 项架构备忘（中文 `pg_trgm`、HNSW 2000 维治理、`ix_jobs_due` 首列 `job_type`、启动期 `verify_embedding_dim`）与 Spec 002 留下的 3 项 Minor（`conn.invalidated`、`samefile` 祖先+自身守卫、逐行 JSONL 读取）已全部在 Spec 003 收口清零。

### 6.3 协作与运行环境备忘
- **开发交付工作流**：每次给 Agent B 派发 Spec 或打回修复，都要在对话中附带一段**完整可复制的提示词**，强调从最新 `main` 切出 `spec/NNN-<name>` 分支、严禁直推 `main`、严禁修改受保护文档和 `evals/`。
- **本机环境**：Python 3.12 (`backend/.venv`)、Docker (`pgvector/pgvector:pg16`) 与本地 `.env`（SiliconFlow `DeepSeek-V3` + `BAAI/bge-m3` 1024 维 + `SEARCH_MIN_DENSE_SIMILARITY=0.50`）均已实测通过；本机暂未安装 `node`/`npx`（M5 前补齐）。根目录未追踪的 `reusable_ai_product_workflow.md` 为用户自留文件，切勿误删或误提交。
- **代码审查 Skill**：全局已安装 `code-review-playbook`（`/Users/kaiwen/.gemini/config/skills/code-review-playbook/SKILL.md`），M4 涉及 `backend/app/services/recall/**`（排序与防幻觉理由）属于 `High` 风险，验收继续走 **`Deep`（3 视角并行 + 源码核实去噪）**。
