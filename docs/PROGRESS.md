# PROGRESS.md — 项目进度与关键决策看板

> **维护者**：Agent A（产品与总负责人）
> **最后更新**：2026-12-24（M5 / Spec 005 已按 Round 3/3 Deep 审查与 Layer A / 真实模型定向体验结果带明确例外封版 `v0.5.0-spec005` 并同步远端；已知草稿丢失、HNSW 误召与中文 Prompt 问题转入 **Spec 006（V1.1 真实体验与质量打磨）** 优先修复）

---

## 1. 当前所处阶段与交接指针

- **当前分支与基线**：`main`（已合并 `Spec 001`～`Spec 005`，最新里程碑标签 **`v0.5.0-spec005`**，远端 `origin` = `https://github.com/KAIWENLUO-Kevin/ai-memory-layer.git`）
- **已完成里程碑**：
  - `Phase 0`（产品 PRD + 系统架构定稿）
  - `M1 / Spec 001`（后端基础骨架 + 7 张 pgvector 表 + 模型抽象层 + 异步捕获与三阶段无锁 Worker）→ Tag **`v0.1.0-spec001`**
  - `M2 / Spec 002`（`evals/` 评测可信根 + `backend/app/evals/` 运行器、指标器与同题配对比较器）→ Tag **`v0.2.0-spec002`**
  - `M3 / Spec 003`（`002` 迁移与 `pg_trgm`/HNSW/图与队列硬约束 + 上下文感知混合检索 RRF + Memory Graph 异步 `link` 管线 + `--suite search` 评测与配对比较 + 首次真实模型基线验证）→ Tag **`v0.3.0-spec003`**
  - `M4 / Spec 004`（`003` 迁移与 `recall_events`/`feedback_actions` 约束索引 + Proactive Recall Engine 多因子打分与防幻觉推荐理由 + 同日幂等缓存 + 5 种反馈动作闭环 + `--suite recall` 评测与配对比较 + 真实模型 `recall` 8/8 全满验证）→ Tag **`v0.4.0-spec004`**
  - `M5 / Spec 005`（FastAPI 精确白名单 CORS + Next.js App Router Web 主应用 + Chrome Manifest V3 端侧捕获插件 + 隔离 E2E 夹具；3 轮 Deep 审查 + Layer A 与真实模型定向体验带明确记录例外封版）→ Tag **`v0.5.0-spec005`**
- **下一步行动者**：**Agent A 起草 `docs/specs/006-v1-polish-and-retrieval-quality.md`（V1.1 真实用户体验与质量提升，High 风险 / Eval 先行）**交人类审阅确认后，再下发 Agent B 在独立分支 `spec/006-v1-polish` 开发。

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
| 2026-12-20 | M5 前端、插件、CORS 与测试补强定稿 | **Next.js App Router + TS + Tailwind + CSS Variables Design Tokens + TanStack Query + `lucide-react`；极简沉静阅读风 + 差异化页面密度 + 四类 AI/意图信息隔离 + Today/Inbox 独立异步加载与差异化聚焦刷新 + Search 零开销同步/UTC 跨日键；FastAPI CORS 精确白名单，插件回环 `host_permissions` + 敏感 URL 清洗 + MV3 Service Worker；Vitest + RTL + 隔离环境人工 E2E** | [005-web-and-extension.md](./specs/005-web-and-extension.md) Rev 2.1；`extension/` 零 `node_modules` 可直接 Load Unpacked |
| 2026-12-24 | Spec 005 带明确例外封版与 Spec 006 拆分策略 | **路线 1：带明确记录的测试边界例外与已知缺陷封版 `v0.5.0-spec005`，将切模式丢草稿、`HNSW` 缩写误召、中文出英文摘要与过度推断等质量问题独立纳入 `Spec 006`（High 风险、Eval 先行、不扩新功能）优先修复** | 严守 3 轮审查上限与 Spec 005 后端红线；不虚报无缺陷或 Layer B 量化达标 |

---

## 3. 里程碑、Spec 与 Git Tag 追踪

| Spec ID | 名称 | 状态 | 负责人 | 审查轮次 | Git Tag | 交付与备注 |
| :--- | :--- | :--- | :--- | :---: | :---: | :--- |
| `000` | Phase 0: PRD & ARCHITECTURE 定稿 | `Done` | Agent A | - | - | [PRD.md](./PRD.md)、[ARCHITECTURE.md](./ARCHITECTURE.md) |
| `001` | M1: 后端骨架、7 表 Schema、模型抽象层与异步捕获管线 | `Done` | Agent B → A | 3 / 3 | `v0.1.0-spec001` | [001-spec](./specs/001-foundation-and-capture.md) / [001-handoff](./handoffs/001-handoff.md)；29/29 tests |
| `002` | M2: Eval 基准集可信根、离线评测 Harness 与配对比较器 | `Done` | Agent A + B → A | 1 / 3 | `v0.2.0-spec002` | [002-spec](./specs/002-eval-harness.md) / [002-handoff](./handoffs/002-handoff.md)；84/84 tests |
| `003` | M3: 混合检索（RRF）与 Memory Graph 自动关联 | `Done` | Agent B → A | 2 / 3 | `v0.3.0-spec003` | [003-spec](./specs/003-hybrid-search-and-graph.md) / [003-handoff](./handoffs/003-handoff.md)；123/123 tests；真实模型 `Recall@5 = 1.0000` |
| `004` | M4: Proactive Recall Engine 与 5 种反馈动作闭环 | `Done` | Agent B → A | 2 / 3 | `v0.4.0-spec004` | [004-spec](./specs/004-proactive-recall.md) / [004-handoff](./handoffs/004-handoff.md)；151/151 tests；真实模型 `recall` 8/8 三指标全 `1.0000` |
| `005` | M5: Next.js Web 主应用 + Chrome 端侧捕获插件 | `Done` | Agent B → A | 3 / 3 | `v0.5.0-spec005` | [005-spec](./specs/005-web-and-extension.md) / [005-handoff](./handoffs/005-handoff.md)；172×2 backend + 81 web/ext tests；带明确例外与延期项封版 |
| `006` | V1.1: 真实用户体验与检索/Prompt 质量提升 | `Next` | Agent A（起草审阅）→ B (`spec/006-v1-polish`) | - | - | High 风险、Eval 先行、不扩新功能（草稿保留 / HNSW 缩写检索 / 中文忠实 Prompt / 展示细节） |

---

## 4. 最新验收与 Eval 基线结论（M5 / `v0.5.0-spec005`）

### 4.1 自动化回归与 Layer A / 真实模型体验结果（诚实记录例外与缺陷）
- **自动化全绿**：后端 `ruff` 49 文件全绿、`EMBEDDING_DIM=1536` 与 `EMBEDDING_DIM=8` 均为 **172 / 172 passed**；Web & 插件 `tsc --noEmit`、`eslint`、`vitest` **6 文件 81 / 81 passed**、`next build --webpack` 5/5 路由全绿；`extension/` 零 `node_modules`。
- **Layer A 真实浏览器联调结果**（隔离库 `memory_e2e` Fake Provider + `memory_real_trial` 真实 SiliconFlow 模型）：
  - **E2E-01（端侧捕获）**：GitHub/博客/知乎选区/公众号正文与真标题 `#activity-name` /快速关窗不丢单/5 秒内跨标签自动刷新（0 次 Recall）/受限页/去重/只读区均实测通过；`⌥S` 在 Ego Lite 未授 `activeTab` 权限时按降级标准明确提示工具栏重试，关闭按钮/`Escape`/`⌘Enter` 均通过。
  - **E2E-02（异步处理、混合检索与关联）**：异步 `ready`、3 种 Web 录入、真实模型 7 条自然语言与仅凭保存意图模糊提问（含 0 术语命中 Chrome MV3、负例 0 命中）及双向关联跳转通过。
  - **E2E-03/04/05 & B4**：冷启动、2.3s 延迟隔离、同日缓存与真实证据回溯、5 种反馈 201 持久化与 Search 零开销原地同步、今日全部处理后整页刷新保持「今日回顾已完成」、去重/失败重试/进程暂停超时离线与恢复、B4.1 24 条混合处理中跨页排序均通过。
- **人类已审阅接受的测试边界例外（不可将本版本描述为无缺陷或全量验证）**：
  1. 插件与 Web 联调在 Ego Lite（Chromium 158）完成，**未单独在标准 Google Chrome 对照验证 `⌥S` 授权**；
  2. 真实模型体验时首页命中今日缓存，**未实测真实模型首次生成（6–10s）时的前端等待体验**，空库首屏加载稳定性由单测覆盖未另建空库复测；
  3. 离线仅实测 FastAPI 进程暂停超时，未测 `ECONNREFUSED` 及插件离线提交；UTC 跨日由假时钟与虚拟时间验证，未跨自然夜实测。
- **Layer B 产品量化指标状态（严格不虚报）**：
  - 主流网页正文抽取完整率 ≥ 95%：**尚未充分验证**；
  - `POST /api/v1/captures` P95 < 300ms 及四口径独立计时统计：**尚未充分验证**（保留 PRD 原指标不变，留待后续大样本专项验证）。

### 4.2 Eval 基准集基线（M4 / `v0.4.0-spec004`，M5 未改动后端 AI/检索逻辑与 `evals/`）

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

1. **审阅并确认 `Spec 006`（V1.1 真实用户体验与质量提升，High 风险 / Eval 先行）**：不扩展新功能，聚焦修复 M5 真实模型体验暴露的已知缺陷：
   - Web 快速录入切换模式保留草稿（`QuickCaptureModal.tsx`）；
   - 技术缩写（如 `HNSW`）被 `pg_trgm` 误召无关文档修复（`backend/app/services/search.py`）+ 搜索筛选状态与结果一致性；
   - 中文笔记默认生成中文 AI 摘要/要点/标签/关联理由 + 忠实限定条件防过度推断（`backend/app/services/llm/__init__.py`）；
   - 展示细节优化（关联类型中文化、到期重现显示「推迟已到期」）；
   - 将 M5 真实体验脱敏样本与搜索题固化为回归测试与 Eval 样例，先建基线再改动，以真实模型同题配对比较验通零回退。
2. **确认后派发 Agent B 在 `spec/006-v1-polish` 开发并执行 Deep 审查与真实模型配对验收**。
3. **本机环境备忘**：尽早通过 `brew install node@22` 固化全局 Node 22（目前临时目录 `/private/tmp/m5.ZtOkRl/bin` 可能被系统回收）。

---

## 6. 给下一位 Agent A 的隐性风险、未决问题与遗留清单（重要备注）

### 6.1 M5 封版遗留的已知缺陷与延期项（已纳入 Spec 006 优先修复）
1. **Web 切录入模式丢草稿**：`QuickCaptureModal.tsx` 使用 `key={mode}` 导致切换 `闪记`/`网页链接`/`导入文件` 时清空标题、正文与意图（实测复现 2/2）。
2. **技术缩写稀疏检索误召**：`backend/app/services/search.py` 中 `:short_words` 仅覆盖 `<= 2` 字符，4 字母缩写 `HNSW` 与含 `HTTP` 的无关文档因共享 `'  h'` 三元组使 `word_similarity = 0.20 >= 0.15`，被误标为 `关键词 · sparse` 命中；同时搜索页切换消费状态筛选后未即时刷新也无未应用提示。
3. **中文笔记输出英文 AI 内容与过度推断**：`backend/app/services/llm/__init__.py` 未显式要求跟随原文语言输出（实测 5/6 中文笔记及复测公众号均输出英文摘要/标签），且存在忽略限定条件与将局部实验外推为 `Optimal performance` 的现象。
4. **轻量展示细节**：到期重现卡片徽章仍显示「已推迟」（应区分「推迟已到期」），关联记忆关系类型直接显示内部英文枚举 `related_topic` / `same_project` 等。
5. **脱敏复现夹具留存**：清库前已从 `memory_real_trial` 导出脱敏后的 6 条合成样本、8 条实测搜索题与 3 项复现记录（不含第三方公众号正文与任何凭证），供 Spec 006 转化为回归测试与 Eval 样例。
6. **V1.5 性能与自动化演进备忘**：`ranking.py` 千条以内性能充裕（超过 2,000+ 条可在 V1.5 改为 Top-20 锚点 HNSW KNN）；Playwright Chromium 扩展自动化 E2E 仍留待后续按需单立 Spec。

### 6.2 已清零的历史遗留
- M1 4 项架构备忘、M2 3 项 Minor、M3 真实联调沉淀的 2 项改进（`LLM_TIMEOUT_SECONDS=60.0` 可配、`evals/understand.py` 瞬时超时有界重试）均已全部收口清零。

### 6.3 协作与运行环境备忘
- **开发交付工作流**：每次给 Agent B 派发 Spec 或打回修复，都要在对话中附带一段**完整可复制的提示词**，强调从最新 `main` 切出 `spec/NNN-<name>` 分支、严禁直推 `main`、严禁修改受保护文档和 `evals/`。
- **本机环境**：Python 3.12 (`backend/.venv`)、Docker (`pgvector/pgvector:pg16`) 与本地 `.env`（SiliconFlow `DeepSeek-V3` + `BAAI/bge-m3` 1024 维 + `SEARCH_MIN_DENSE_SIMILARITY=0.50`）均已实测通过；进入 M5 前需安装 `node`/`npx`。根目录未追踪的 `reusable_ai_product_workflow.md` 为用户自留文件，切勿误删或误提交。
- **代码审查 Skill**：全局已安装 `code-review-playbook`（`/Users/kaiwen/.gemini/config/skills/code-review-playbook/SKILL.md`），M5 涉及 `web/src/**`、`extension/src/**`（`Medium` / `Standard`；若触及 CORS/权限边界按 `High` / `Deep` 审查）。
