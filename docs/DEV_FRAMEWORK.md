# AI Memory Layer — 完整开发框架与双 Agent 协作手册

> **文档性质**：活文档（Living Document），随项目演进持续维护。
> **适用对象**：人类产品负责人（你）、Agent A（产品与总负责人）、Agent B（开发工程师）。

---

## 一、开发框架总览（黄金 4 件套）

本项目放弃重型多角色文档仪式（如完整 BMAD）与前期重运维 CI，采用 **「轻量 SDD + Eval 先行 + TDD 执行 + Anthropic 分层审查」** 的精简工业级框架：

| 层级 | 组件 | 核心作用 | 状态 |
| :--- | :--- | :--- | :--- |
| **1. AI 架构智囊** | `ai-agents-in-depth`（全局 Skill） | 指导记忆模型、混合检索、上下文召回、MCP 工具接口与评估设计 | ✅ 已安装 |
| **2. 规范防漂移层** | `AGENTS.md` + `docs/PROGRESS.md` + `docs/specs/` | 跨对话持久化上下文、架构宪法与竖切任务契约 | ✅ 已初始化 |
| **3. 工程执行护栏** | `obra/superpowers`（全局 Skill） | 约束 Agent B 走 `Plan → TDD → Implement → Debug` 闭环 | ⏳ 待安装 |
| **4. 质量与安全门禁** | `code-review-playbook`（全局 Skill）+ `REVIEW.md` | Agent A 验收专用：风险分层、并行多视角审查、核实去噪、增量 Diff、3 轮上限 | ✅ 已安装 |

> **演进预留**：当 MVP 跑通并准备开源、多人协作或上线生产时，再补充 GitHub Actions（自动化测试 CI + `anthropics/claude-code-security-review`）。

---

## 二、五阶段端到端开发流程

```mermaid
flowchart LR
    P0["Phase 0: 拍板定型<br/>路线/MVP/技术栈 → PRD & ARCH"] --> P1["Phase 1: 骨架与契约<br/>细化 REVIEW.md + 拆分 Specs"]
    P1 --> P2["Phase 2: Eval 先行<br/>20~50 条真实收藏 Golden Set"]
    P2 --> P3["Phase 3: 竖切开发循环<br/>Agent A 出 Spec ↔ Agent B TDD 实现"]
    P3 --> P4["Phase 4: 验收与审查<br/>运行验证 + Eval + code-review-playbook"]
```

### Phase 0：产品边界与架构定型（Agent A 主导）
- 拍板两大关键决策：① 路线 A（基于 OmniBox 外挂 Recall 层）vs 路线 B（原生 Recall 架构）；② MVP 首发形态与技术栈。
- 产出：`docs/PRD.md`（含明确 Anti-Goals）与 `docs/ARCHITECTURE.md`（含核心数据 Schema：`memory_items`, `user_intent`, `memory_edges`, `recall_events`, `feedback_actions`）。

### Phase 1：竖切 Spec 拆解（Agent A 主导）
- 将 MVP 拆为端到端可演示的竖切里程碑（示例：`001-capture` → `002-understand` → `003-inbox-search` → `004-proactive-recall` → `005-feedback-loop`）。
- 根据确定的技术栈，补充 `REVIEW.md` 中的具体目录路径与安全/RAG 检查项。

### Phase 2：Eval 先行（Agent A + 人类共同构建）
- **AI 产品的核心防线**：先收集 20～50 条真实收藏样本（微信、小红书、GitHub、博客、论文等）沉淀到 `evals/`。
- 定义核心评测维度：解析完整率、保存意图保留度、跨记忆关联准确度、每日召回解释质量（是否让人想点开）。
- 后续每次修改 Prompt、召回排序公式或检索策略，必须重跑 Eval 对比基线。

### Phase 3：受控工程实现（Agent B 主导）
- Agent B 每次只领取**一个** `docs/specs/NNN-*.md`。
- 严格遵守 TDD 与最小改动原则：先写验收测试（Red）→ 实现功能（Green）→ 重构（Refactor）。
- 完成后提交 Git Commit（或保持清晰工作区 Diff）并填写 Handoff 交付单。

### Phase 4：独立验证与分层审查（Agent A 主导）
Agent A 收到 Agent B 的交付后，按 **3 步验收门禁** 执行：
1. **Spec 符合度检查**：逐条核对 Spec 验收标准，确认无遗漏、无范围蔓延、无越权修改。
2. **确定性验证 + Eval 验证**：确认单测/集成测试/构建通过；涉及 AI 管道或召回逻辑时，核查 Eval 指标未回退。
3. **代码审查门禁**：调用 `code-review-playbook` 按 `REVIEW.md` 风险分层审查（High 走 `Deep`，Medium 走 `Standard`，Low 走 `Quick`）：
   - 发现 `🔴 Blocker` 或 `🟠 Major` → 生成精确修改清单打回 Agent B；
   - **第 2～3 轮只审增量 Diff**；
   - **3 轮上限**：若 3 轮仍未收敛，停止微调，由 Agent A 与人类共同重审 Spec 或架构方案。

---

## 三、双 Agent 标准化交接模板

> 每次交接直接写入对应文件或贴给对方 Agent，确保跨对话零信息丢失。

### 模板 1：任务下发单（Agent A → Agent B，存放在 `docs/specs/NNN-<name>.md`）

```markdown
# Spec NNN: <功能名称>

- **所属里程碑**: M1 / M2 / ...
- **风险等级**: Low / Medium / High（决定审查深度）
- **状态**: Draft | Ready for Dev | In Review | Done

## 1. 目标与用户价值
<1~3 句话说清楚解决什么问题>

## 2. 范围边界
- **In Scope**: ...
- **Out of Scope（严禁顺手做）**: ...

## 3. 接口 / Schema / 交互契约
<明确输入输出、数据结构、文件位置、错误处理要求>

## 4. 验收标准（Acceptance Criteria）
- [ ] AC1: ...
- [ ] AC2: ...
- [ ] 测试要求: <需要补充哪些单测/集成测试>
- [ ] Eval 要求: <如涉及 AI/Recall，需满足什么评测门槛>
```

### 模板 2：开发交付单（Agent B → Agent A，附在任务完成回复或写入 `docs/handoffs/NNN-handoff.md`）

```markdown
# Handoff NNN: <功能名称>（Round 1/3）

- **对应 Spec**: `docs/specs/NNN-<name>.md`
- **Git 范围**: `<commit-hash 或 branch diff>`
- **改动文件清单**:
  - `path/to/file` — <一句话说明>
- **验收标准自查**:
  - [x] AC1 — <如何验证的>
  - [x] AC2 — <如何验证的>
- **本地检查结果**:
  - Lint / Typecheck: Pass / Fail
  - Unit / Integration Tests: `<命令与通过数>`
  - Eval（如适用）: `<指标对比>`
- **偏离 Spec 或风险提示**: <无 / 具体说明，绝不隐瞒>
```

---

## 四、Git 版本管理与发布规范

1. **单主干模型（`main`）**：`main` 是唯一稳定主干，始终保持全量测试绿灯与迁移可运行。
2. **Spec 特性分支（自 Spec 002 起强制执行）**：
   - 每个 Spec 从最新 `main` 切出独立分支：`spec/NNN-<short-name>`（例如 `spec/003-hybrid-search`）；
   - **Agent B 严禁直接向 `main` 提交代码**，所有开发与 Round 2/3 修复提交均发生在对应 `spec/NNN-*` 分支上；
   - Agent A 验收通过后，负责将分支合并回 `main` 并清理临时分支。
3. **Prompt 与 Eval 同库追踪**：
   - 核心 LLM Prompt、输出 Schema 与 `evals/` 样本集/评测脚本全部与业务代码同库版本管理；
   - 任何 Prompt 或检索/召回策略变更必须伴随 Eval 结果记录，防止不可追踪的“暗改”。
4. **里程碑 Tag 封版**：
   - 每个 Spec/里程碑合入 `main` 后，由 Agent A 创建附注标签（格式 `v0.<milestone>.0-specNNN`，如 `v0.1.0-spec001`），作为可回滚的发布基线。
5. **敏感信息防泄**：
   - `.env`、私钥证书（`*.pem`, `*.key`, `*.p12`, `*.pfx`, `*.crt`）、本地数据/转储（`*.sql`, `*.dump`, `*.db`, `*.sqlite*`）与日志（`*.log`）均由 `.gitignore` 强制排除，严禁入库。

---

## 五、推荐参考手册（按需查阅）

1. **Chip Huyen《AI Engineering》**：RAG 检索、Eval 评测、反馈闭环与个人化排序。
2. **Anthropic《Building Effective Agents》&《Effective Context Engineering》**：确定性 Pipeline 与 Agent 边界、长记忆上下文治理。
3. **Anthropic《How the Claude Code team does code review》**：分层审查、投票去噪、增量 Diff 与 3 轮上限（已内化到全局 `code-review-playbook` Skill）。
4. **本地 `ai-agents-in-depth` Skill**：按章节随时检索记忆架构、工具接口与评估最佳实践。
