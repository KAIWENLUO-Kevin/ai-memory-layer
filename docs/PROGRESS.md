# PROGRESS.md — 项目进度与关键决策看板

> **维护者**：Agent A（产品与总负责人）
> **最后更新**：2026-12-20

---

## 1. 当前所处阶段
- **当前阶段**：`Phase 2 / M2 已验收封版（v0.2.0-spec002） → 准备进入 Phase 3 / M3（混合检索 RRF + Memory Graph 自动关联）`
- **下一行动者**：人类确认同步推送 `main` 与 `v0.2.0-spec002` 到远端后，由 **Agent A** 编写 **Spec 003**，随后移交 **Agent B** 在独立分支 `spec/003-hybrid-search-and-graph` 上开发。

---

## 2. 已锁定的关键决策（Decision Log）

| 日期 | 决策项 | 结论 | 备注 |
| :--- | :--- | :--- | :--- |
| 2026-12-19 | 竞品对标与差异化定位 | 聚焦 **AI Memory Layer（保存意图 + 消化收件箱 + 主动召回 + 反馈闭环）** | [omnibox_teardown_report.md](../omnibox_teardown_report.md) |
| 2026-12-20 | 开发框架与协作模式 | **轻量 SDD + Eval 先行 + TDD + Anthropic 分层审查**；双 Agent 分离（Agent A 负责产品/架构/验收，Agent B 负责开发），文件交接 | [AGENTS.md](../AGENTS.md)、[DEV_FRAMEWORK.md](./DEV_FRAMEWORK.md) |
| 2026-12-20 | 架构路线 | **路线 B：原生 Recall 架构**（从零设计 Schema，内置 `user_intent` / `memory_edges` / `recall_events` / `feedback_actions`） | [ARCHITECTURE.md](./ARCHITECTURE.md) |
| 2026-12-20 | MVP 首发形态 | **Web 主应用（Inbox + 每日主动召回 + 语义搜索）+ 轻量 Chrome 插件（端侧捕获 + 保存意图）** | [PRD.md](./PRD.md) |
| 2026-12-20 | 技术栈 | **Python 3.11+ (FastAPI) + Next.js (TS) + PostgreSQL 16 (`pgvector`) + Chrome Extension (MV3)** | 本机待装 Node（M5 前补齐） |
| 2026-12-20 | 模型接入策略 | **模型无关的 OpenAI 兼容抽象层**（支持自由切换 DeepSeek / OpenAI / Gemini / Claude / 本地 Ollama） | [ARCHITECTURE.md](./ARCHITECTURE.md) |
| 2026-12-20 | Git 版本管理规范 | **单主干 `main` + 自 Spec 002 起按 `spec/NNN-<name>` 切独立分支（B 严禁直推 `main`）+ Prompt 与 Eval 同库追踪 + 里程碑打 Tag** | [AGENTS.md](../AGENTS.md)、[DEV_FRAMEWORK.md](./DEV_FRAMEWORK.md) |

---

## 3. 环境待办提醒
- 本机当前未检测到 `node` / `npx`（在进入 M5 前端/插件开发前需安装 Node.js；若希望给 Agent B 启用 `obra/superpowers`，装完 Node 后运行 `npx skills add obra/superpowers -g -y` 即可）。
- M1（后端 + PostgreSQL `pgvector`）已在本机 Python 3.12 + Docker 下完成全量验证。

---

## 4. 里程碑与 Spec 追踪

| Spec ID | 名称 | 状态 | 负责人 | 审查轮次 | 备注 |
| :--- | :--- | :--- | :--- | :---: | :--- |
| `000` | Phase 0: PRD & ARCHITECTURE 定稿 | `Done` | Agent A | - | 已定稿 |
| `001` | M1: 后端基础骨架、核心 Schema、模型抽象层与异步捕获管线 | `Done` | Agent B → A | 3 / 3 | Round 3 终审通过（29/29 tests，0 Blocker/0 Major），已打标签 `v0.1.0-spec001` |
| `002` | M2: Eval 基准集与理解/检索评测框架 | `Done` | Agent A + B → A | 1 / 3 | Round 1 一次通过（84/84 tests，0 Blocker/0 Major/3 Minor），已合入 `main` 并打标签 `v0.2.0-spec002` |
| `003` | M3: 混合检索（RRF）与 Memory Graph 自动关联 | `Next` | Agent A → B (`spec/003-hybrid-search-and-graph`) | - | *架构备忘：补齐中文 `pg_trgm`/CJK 分词、`pgvector` HNSW 索引、`ix_jobs_due` 首列 `job_type`，接入 `evals` Search 套件测 Recall@5* |
| `004` | M4: Proactive Recall Engine 与反馈闭环 | `Pending` | Agent B | - | - |
| `005` | M5: Next.js Web 主应用 + Chrome 端侧捕获插件 | `Pending` | Agent B | - | - |
