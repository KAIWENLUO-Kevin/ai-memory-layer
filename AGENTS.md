# AGENTS.md — AI Memory Layer 项目宪法（新对话必读入口）

> 本文件是本仓库的最高级上下文入口。**任何新开启的对话或 Agent 在开始工作前，必须先阅读本文件与 [docs/PROGRESS.md](./docs/PROGRESS.md)。**

---

## 1. 项目一句话定位
打造一款以 **主动式记忆与召回（AI Memory Layer）** 为核心的个人 AI 产品：
`Intent-First Capture（端侧优先捕获 + 保存意图）→ Understand & Memory Graph → Knowledge Inbox → Proactive Recall Engine → Action & Feedback Loop`

- **前置调研基线**：[omnibox_teardown_report.md](./omnibox_teardown_report.md)
- **核心防跑偏红线（Anti-Goals）**：V1 阶段**不做**团队协作、权限体系、重型富文本协同编辑、复杂商业化计费；**不迷信**纯服务端爬虫抓国内平台（坚持端侧采集优先）。

---

## 2. 双 Agent 协作角色与权限边界

本项目采用 **「总负责人（PM/架构/验收） + 开发执行（Builder）」双 Agent 分离模式**，**所有交接必须通过仓库文件完成，严禁依赖口头转述**。

### Agent A：产品与总负责人（Lead / PM / Architect / Verifier）
- **职责**：需求拆解、架构与 Schema 设计、编写竖切 `docs/specs/NNN-*.md`、维护 Eval Golden Set、审查与验收开发交付物、更新 [docs/PROGRESS.md](./docs/PROGRESS.md)。
- **写权限**：`AGENTS.md`、`REVIEW.md`、`docs/**`、`evals/**`（不直接大规模写业务实现代码）。
- **核心调用 Skill**：`ai-agents-in-depth`（架构与 RAG/记忆/Eval 评审）、`code-review-playbook`（分层审查与验收）。

### Agent B：开发工程师（Builder / Developer）
- **职责**：严格按指定 `docs/specs/NNN-*.md` 编写实现代码与自动化测试（TDD）、本地跑通校验、按模板提交 Handoff 交付单。
- **写权限**：`backend/**`、`web/**`、`extension/**`、`docker-compose.yml` 及当前 Spec 明确允许的配置文件。
- **严禁事项**：
  - 禁止擅自修改 `PRD.md`、`ARCHITECTURE.md`、`REVIEW.md`、`evals/` 中的验收基准或跳过测试；
  - 禁止超出当前 Spec 范围顺手“加功能”或大改无关代码；
  - **自 Spec 002 起，禁止直接 commit 到 `main` 分支**，必须在对应 `spec/NNN-<name>` 分支开发与提交；
  - 若实现中发现 Spec 矛盾或架构阻塞，必须停止编码并在交付单中上报 Agent A 裁决。
- **核心调用 Skill**：`obra/superpowers`（`writing-plans` / TDD / `systematic-debugging`，待安装后启用）。

---

## 3. Git 版本管理规范（铁律）

- **单主干 `main`**：唯一稳定主干，仅接收经 Agent A 验收通过的代码与文档。
- **Spec 独立分支（自 Spec 002 起）**：每个 Spec 必须从最新 `main` 切出独立分支 `spec/NNN-<name>`（例如 `spec/002-eval-harness`），**Agent B 严禁直接 commit 到 `main`**；验收通过后由 Agent A 合并回 `main`。
- **Prompt 与 Eval 同库追踪**：所有核心 Prompt 模板、`evals/` Golden Set 与评测脚本均纳入本 Git 仓库统一版本管理，确保效果变化与代码变更完全可追溯。
- **里程碑打 Tag**：每个 Spec/里程碑验收通过并合入 `main` 后，由 Agent A 打语义化里程碑标签（如 `v0.1.0-spec001`）。

---

## 4. 新对话启动 Checklist（30 秒进入状态）

无论你是哪一个 Agent，新开对话时按顺序执行：
1. 读本文件（`AGENTS.md`）确认角色与红线；
2. 读 [docs/PROGRESS.md](./docs/PROGRESS.md) 确认当前阶段、已锁定决策与待办任务；
3. 读 [docs/DEV_FRAMEWORK.md](./docs/DEV_FRAMEWORK.md) 了解完整流程、交接模板与验收门禁；
4. 若你是 **Agent B（开发）**：只专注用户指定的单个 `docs/specs/NNN-*.md` 和 [REVIEW.md](./REVIEW.md)。

---

## 5. 核心文档索引
- 开发框架与双 Agent 协作手册：[docs/DEV_FRAMEWORK.md](./docs/DEV_FRAMEWORK.md)
- 项目进度与决策看板：[docs/PROGRESS.md](./docs/PROGRESS.md)
- 代码审查契约与风险分层：[REVIEW.md](./REVIEW.md)
- 竞品深度调研报告：[omnibox_teardown_report.md](./omnibox_teardown_report.md)
- 产品需求文档（V1 MVP）：[docs/PRD.md](./docs/PRD.md)
- 系统架构与核心 Schema：[docs/ARCHITECTURE.md](./docs/ARCHITECTURE.md)
- 竖切任务 Spec 目录：`docs/specs/`（交接单见 `docs/handoffs/`）
- 评测可信根（Golden Set 与 Rubric）：[evals/README.md](./evals/README.md)

> **协作提示**：每次 Agent A 下发 Spec 或打回修复给 Agent B 时，除写入仓库文件外，请同时向用户输出一段**可直接复制粘贴给 Agent B 的完整启动提示词**（明确分支名 `spec/NNN-<name>`、受保护文件红线与验收命令）。
