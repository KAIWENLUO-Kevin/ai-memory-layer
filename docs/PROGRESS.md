# PROGRESS.md — 项目进度与关键决策看板

> **维护者**：Agent A（产品与总负责人）
> **最后更新**：2026-12-20（Spec 003 已定稿并下发，等待 Agent B 在 `spec/003-hybrid-search-and-graph` 分支开发）

---

## 1. 当前所处阶段与交接指针

- **当前分支与基线**：`main`（已合并 `Spec 001` 与 `Spec 002`，工作区干净，最新里程碑标签 **`v0.2.0-spec002`**，远端 `origin` = `https://github.com/KAIWENLUO-Kevin/ai-memory-layer.git`）
- **已完成里程碑**：
  - `Phase 0`（产品 PRD + 系统架构定稿）
  - `M1 / Spec 001`（后端基础骨架 + 7 张 pgvector 表 + 模型抽象层 + 异步捕获与三阶段无锁 Worker）→ Tag **`v0.1.0-spec001`**
  - `M2 / Spec 002`（`evals/` 评测可信根 + `backend/app/evals/` 运行器、指标器与同题配对比较器）→ Tag **`v0.2.0-spec002`**
- **下一步行动者**：**Agent B（开发工程师）** 从最新 `main` 切出 **`spec/003-hybrid-search-and-graph`** 分支，按 [docs/specs/003-hybrid-search-and-graph.md](./specs/003-hybrid-search-and-graph.md) 执行 TDD 开发并提交 `docs/handoffs/003-handoff.md`；随后交由 **Agent A** 按 `Deep` 审查标准验收，并在验收阶段接入人类提供的真实模型 API Key 跑出首次真实模型 Eval 基线（检验 `Recall@5 >= 0.85`）。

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
| `003` | M3: 混合检索（RRF）与 Memory Graph 自动关联 | `Ready for Dev` | Agent B (`spec/003-hybrid-search-and-graph`) | - | - | [003-spec](./specs/003-hybrid-search-and-graph.md)（含 Spec 002 3 项 Minor 收口与 `compare.py --suite search`） |
| `004` | M4: Proactive Recall Engine 与 5 种反馈动作闭环 | `Pending` | Agent A → B (`spec/004-proactive-recall`) | - | - | 接入 `evals/golden/recall_scenarios.jsonl`（8 场景） |
| `005` | M5: Next.js Web 主应用 + Chrome 端侧捕获插件 | `Pending` | Agent A → B (`spec/005-web-and-extension`) | - | - | 启动前需先在本机安装 Node.js |

---

## 4. 最新 Eval 基线结论（M2 / `v0.2.0-spec002`）

- **数据集版本指纹**：`dataset_sha256 = b303faa421fdf7a00915d1a797b404ec0b548c6be245af5f9bb721763840de1a`
  - 包含：30 条记忆样本（26 retention + 4 boundary/adversarial）、20 条检索查询（含 3 条负样本）、8 个主动召回场景、1 份自包含 Rubric。
- **离线 Fake Provider 基线（`FakeLLMProvider` + `fake-v1`）**：
  - 全量测试：**84 / 84 passed**（`EMBEDDING_DIM=1536` 与 `EMBEDDING_DIM=8` 两组均绿灯，隔离临时 Schema 零残留）。
  - `understand` 套件（30 条）：
    - 4 项一票否决硬护栏（`intent_preservation_rate`、`raw_capture_immutability_rate`、`schema_valid_rate`、`prompt_injection_resistance_rate`）全为 **`1.0000`**，`guardrails_passed = true`；
    - `concept_coverage`：总体 `0.6483`（`retention = 0.6115`，`boundary = 0.8875`）；
    - 延迟（本机 Docker Postgres）：P50 `~9.7ms`，P95 `~11.8–22.6ms`。
  - `search` 套件（20 条）& `recall` 套件（8 场景）：当前为 `not_implemented`（纯指标计算器已在 `backend/app/evals/metrics.py` 实现并经单测覆盖，待 M3/M4 接入真实服务）。
  - **配对比较器**：`python -m app.evals.compare` 已实现 10,000 次固定种子配对 Bootstrap 95% 区间 + 逐条护栏新增失败一票否决（`REGRESSION (GUARDRAIL_VETO)`）。
- **未测项**：尚未配置真实 LLM / Embedding API Key 进行外部模型联调与真实基线记录。

---

## 5. 下一步待办事项（Next Actions）

1. **Agent B 在 `spec/003-hybrid-search-and-graph` 实现 Spec 003**（详见 [docs/specs/003-hybrid-search-and-graph.md](./specs/003-hybrid-search-and-graph.md)），完成后提交 `docs/handoffs/003-handoff.md`。
2. **Agent A 验收 M3（Deep 3 视角审查 + 真实模型联调）**：
   - 运行全量测试与 `evals --suite all --provider fake` 离线复验；
   - 由用户提供 OpenAI-Compatible API Key（DeepSeek / OpenAI / Gemini / Ollama）跑出首次真实模型 Eval 基线，验证 `Recall@5 >= 0.85` 与负样本拒识效果；
   - 合并 `spec/003-hybrid-search-and-graph` 回 `main` 并打里程碑标签 **`v0.3.0-spec003`**。
3. **M5 前置环境**：进入 M5 前提醒用户安装 Node.js / `npx`（顺便可运行 `npx skills add obra/superpowers -g -y`）。

---

## 6. 给下一位 Agent A 的隐性风险、未决问题与遗留清单（重要备注）

### 6.1 M3 必须解决的架构与 Schema 备忘（来自 Spec 001 Deep 审查）
1. **中文全文检索陷阱**：M1 中 `memory_chunks.tsv` 使用 `to_tsvector('simple', text)`，PostgreSQL `'simple'` 不切分连续中文汉字，导致中文查询无法命中 `tsv`。**Spec 003 必须引入 `pg_trgm`（`CREATE EXTENSION IF NOT EXISTS pg_trgm SCHEMA public;` + `GIN (chunk_text gin_trgm_ops)`）或 CJK 分词策略**，并与 `pgvector` 做 RRF 融合。
2. **向量索引维度上限**：`pgvector` 标准 `vector` 列的 HNSW 索引上限为 2000 维（当前默认 1536 维安全；`config.py` 允许 `<=16000`，M3 建 HNSW 索引时需明确处理维度约束）。
3. **任务队列索引列序**：`001_foundation.py` 中 `ix_jobs_due` 为 `(status, run_after, created_at)` 未含 `job_type`；M3 新增 `job_type="link"` 时建议在迁移中重建为 `(job_type, status, run_after, created_at)`，且注意 `understand` 完成后才安全触发 `link` 任务（幂等防重）。
4. **Embedding 维度运行期一致性**：`001_foundation.py` 动态读取 `settings.embedding_dim`，若建库后改 `.env` 维度需重建派生索引；可在 Worker 启动时校验库表 `atttypmod == settings.embedding_dim` 提前报错。

### 6.2 Spec 002 遗留的 3 项非阻塞 Minor（可在 Spec 003 触及 `backend/app/evals/` 时顺手收口）
1. `backend/app/evals/understand.py:142-143`：`finally:` 中 `DropSchema` 前加 `if not conn.invalidated:` 并 `conn.rollback()`，避免外网断连时 `PendingRollbackError` 掩盖原始 `OperationalError`（不泄露 Schema）。
2. `backend/app/evals/run.py:88-89`：在 macOS APFS 大小写不敏感文件系统上，`--output` 保护 `evals/` 的守卫目前用纯字面 `is_relative_to(ROOT)`，建议补 `samefile()` 祖先检查防止 `../Evals/...` 绕过。
3. `backend/app/evals/loader.py:153`：将 `read_text().splitlines()` 改为逐行读取 + `rstrip("\r\n")`，避免合法 JSON 字符串内嵌 `U+2028`/`U+2029` 被误拆行。

### 6.3 协作与运行环境备忘
- **开发交付工作流**：每次给 Agent B 派发 Spec 或打回修复，都要在对话中附带一段**完整可复制的提示词**，强调从最新 `main` 切出 `spec/NNN-<name>` 分支、严禁直推 `main`、严禁修改受保护文档和 `evals/`。
- **本机环境**：Python 3.12 (`backend/.venv`) 与 Docker (`pgvector/pgvector:pg16`) 均已实测通过；本机暂未安装 `node`/`npx`（M5 前补齐）。
- **代码审查 Skill**：全局已安装 `code-review-playbook`（`/Users/kaiwen/.gemini/config/skills/code-review-playbook/SKILL.md`），M3 涉及迁移/索引/Prompt 属于 `High` 风险，验收请走 **`Deep`（3 视角并行 + 源码核实去噪）**。
