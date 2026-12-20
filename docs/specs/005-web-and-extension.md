# Spec 005: Next.js Web 主应用 + Chrome Manifest V3 端侧捕获插件（V1 MVP 收官）

- **所属里程碑**: M5（V1 MVP 端到端闭环收官）
- **Git 分支（铁律）**: 必须从最新 `main` 切出独立分支 **`spec/005-web-and-extension`** 开发与提交，**严禁直接 commit 到 `main`**
- **风险等级**: **High**（触及 FastAPI CORS 跨域安全边界与 `extension/manifest.json` 浏览器权限边界 → 验收走 `Deep` 3 视角并行审查 + 核实去噪；`web/src/**` 与 `extension/src/**` 覆盖功能、契约、状态一致性与安全审查）
- **状态**: Ready for Dev（Rev 2.1：已补齐 3 种 Web 录入与页面完整契约、可复现 E2E 隔离数据准备、插件/Manifest/URL 隐私统一边界、差异化刷新与 Search/跨日/冷却态缓存同步、Inbox/Detail 真实 Schema 对齐、重复收藏保守文案及 Layer A/B 验收分层）
- **前置必读**: [AGENTS.md](../../AGENTS.md)、[REVIEW.md](../../REVIEW.md)、[docs/DEV_FRAMEWORK.md](../DEV_FRAMEWORK.md)、[docs/PRD.md](../PRD.md)、[docs/ARCHITECTURE.md](../ARCHITECTURE.md)、[docs/PROGRESS.md](../PROGRESS.md)

---

## 1. 产品目标与核心价值

完成 AI Memory Layer V1 MVP 最后一公里，让完整主闭环真实可运行、可验证：

`浏览器端侧捕获 + 保存意图 → 后台异步理解与建图 → Knowledge Inbox → 每日主动重现 → 混合语义检索 → 5 种反馈闭环 → 后续召回优化`

最终验收始终围绕一个核心问题：**当用户过去随手收藏的一篇文章在今天被恰当重现，并准确呈现用户当初的保存意图、当前推荐理由及真实关联证据时，用户能否清晰回答“当初为什么存它 / 为什么今天推给我 / 依据是什么 / 现在能做什么”？**

---

## 2. 已锁定技术决策与取舍依据

| 决策域 | 已锁定方案 | 关键取舍依据 |
| :--- | :--- | :--- |
| **Web 核心栈** | Next.js (App Router) + TypeScript (`strict: true`) + Tailwind CSS + CSS Variables Design Tokens + `lucide-react` | 轻依赖、构建快、视觉统一；不引入重型企业 UI 框架或 Redux |
| **服务端状态管理** | **TanStack Query (`@tanstack/react-query`)** + React 原生局部状态 | 极轻解决多视图共享 Memory 的缓存同步、请求去重、差异化刷新策略、防重复提交与失败回滚 |
| **无样式交互原语** | 优先轻量语义组件 + 键盘/焦点可访问性；仅在 Modal/Popover 有需要时按需引入单个无样式原语（如 `@radix-ui/react-dialog`），禁止全套重型 UI 封装 | 避免过度抽象，同时保证弹窗 Esc 关闭与焦点管理可靠 |
| **Chrome 插件形态** | Manifest V3 + 原生 ES Module + JSDoc `// @ts-check`（纳入 `tsc --noEmit` 类型检查）+ 轻量 Service Worker（`background.js`） | 保持轻量零构建直出、`extension/` 零 `node_modules` 可直接 Load Unpacked；由 Service Worker 执行提交以降低关闭 Popup 中断请求的风险（不做硬性代码行数限制，以安全校验与可维护性优先） |
| **前后端通信与安全** | Next.js (`localhost:3000`) 直连 FastAPI (`127.0.0.1:8000`)；FastAPI 仅允许显式白名单来源；插件声明最窄回环 `host_permissions` 并与应用层基地址白名单严格一致 | 明确区分 CORS（限制普通网页跨源读取）与身份认证/扩展权限模型，V1 严格限定本机回环可信环境，绝不申请 `<all_urls>` |
| **测试策略** | Vitest + React Testing Library + `tsc` + ESLint + `next build` + Python `pytest`/`ruff` + 隔离环境真实浏览器人工 E2E 验收清单 | 保持单 Spec 体量可控在 3 轮审查内收敛；Playwright 自动化浏览器套件按需延后至独立 `Spec 006` |

---

## 3. 范围边界与允许修改文件

### 3.1 允许 Agent B 修改 / 新增的文件范围
- **后端（严格最小化）**：`backend/app/core/config.py`、`backend/app/main.py`、`backend/tests/test_cors.py`
- **隔离 E2E 验收数据辅助（仅测试支持，不改动生产业务逻辑）**：`backend/tests/seed_e2e.py`（可选新增独立测试夹具脚本，仅面向隔离 Schema/测试库，用于 §10.2 场景 B 的确定性数据准备与清理）
- **前端与插件**：`web/**`（新建）、`extension/**`（新建，且**严禁在 `extension/` 内生成 `node_modules/`**）
- **根配置最小补充**：`.env.example`（仅补充 `CORS_ALLOW_ORIGINS` 示例注释）、`.gitignore`（仅追加前端构建/依赖忽略项）
- **交付单**：`docs/handoffs/005-handoff.md`

### 3.2 Out of Scope 与红线（严禁触碰）
- **严禁修改受保护文件与可信根**：`AGENTS.md`、`REVIEW.md`、`docs/PRD.md`、`docs/ARCHITECTURE.md`、`docs/PROGRESS.md`、`evals/**`、根目录 `.env`、根目录未追踪的 `reusable_ai_product_workflow.md`。
- **严禁直接 commit 到 `main` 分支**（全部提交必须在 `spec/005-web-and-extension`）。
- **严禁触碰后端核心业务**：不得修改 Alembic 迁移、`backend/app/models/**`、`backend/app/services/**`、`backend/app/workers/**`、`backend/app/evals/**`、`backend/app/api/v1/routes.py`（不得修改生产召回排序算法、默认阈值、去重策略或业务 Schema）。
- **严守 PRD Anti-Goals**：不做 Redux、GraphQL、独立 BFF、多用户登录/OAuth、团队协作、商业化计费、重型富文本编辑器、3D/复杂图谱引擎（Memory Graph 采用可解释关联列表即可）、服务端硬爬国内平台、WebSocket/SSE 实时推送、复杂离线同步队列、V1.5 浏览器侧边栏主动推送或 MCP Server。

---

## 4. 后端最小适配：FastAPI CORS 精确白名单（High Risk）

1. **配置项（`backend/app/core/config.py`）**：
   - 新增 `cors_allow_origins: list[str]`，默认值严格为 `["http://localhost:3000", "http://127.0.0.1:3000"]`。
   - 支持 `.env` 中传入 JSON 数组或逗号分隔字符串（自动去空白与空项）。
   - **强校验规则**：
     - 严禁包含 `"*"`（直接抛出 `ValueError`）；
     - 每一项必须为合法源（`http://<host>[:port]`、`https://<host>[:port]`，或用户显式配置的**单个精确扩展 ID** `chrome-extension://<32位a-p字符>`，不含用户名密码、路径、查询参数、片段或通配符）。
   - **不默认启用宽泛正则放行全部 `chrome-extension://`**。
2. **中间件（`backend/app/main.py`）**：
   - 挂载 `CORSMiddleware`：
     - `allow_origins=settings.cors_allow_origins`
     - `allow_credentials=False`（V1 无 Cookie 鉴权，禁止与任何宽泛来源组合）
     - `allow_methods=["GET", "POST", "OPTIONS"]`
     - `allow_headers=["Content-Type", "Accept"]`
3. **CORS 与安全边界准确声明**：
   - **职责区分**：FastAPI CORS 仅用于控制**浏览器普通网页**的跨源脚本读取权限；Chrome 扩展在声明匹配 `host_permissions` 时，其扩展上下文网络请求不受普通网页 CORS 拦截，因此精确 CORS 白名单**不等同于服务端身份认证，也不能单独阻止本机已获对应主机权限的其他扩展访问无鉴权 API**。
   - **部署边界**：V1 基于**本机个人可信回环环境（默认监听 `127.0.0.1`、无用户鉴权）**设计，严禁将本地开发配置直接暴露至公网。
4. **单测（`backend/tests/test_cors.py`）**：
   - 授权来源（`http://localhost:3000`、`http://127.0.0.1:3000` 及显式配置的单个 `chrome-extension://<32-char>`）：预检 `OPTIONS` 与实际请求均返回匹配的 `Access-Control-Allow-Origin`，且不返回 `Access-Control-Allow-Credentials: true`；
   - 非授权来源（`https://evil.example.com`、未配置端口 `http://localhost:3001`、未显式配置的 `chrome-extension://aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa`）：预检 `OPTIONS` 被拒绝（`400` 且无 `Access-Control-Allow-Origin`），普通 `GET` 请求**不返回** `Access-Control-Allow-Origin` 响应头（不错误要求 `CORSMiddleware` 在服务端拦截所有非预检普通 HTTP 请求）；
   - 配置校验：验证 `Settings(cors_allow_origins=["*"])`、带通配符/非法 scheme/带 path 的 origin 均被拒绝，逗号分隔字符串解析正确。

---

## 5. 轻量统一设计系统、信息架构与核心页面契约（Web `web/`）

### 5.1 视觉定位与 Design Tokens（`web/src/app/globals.css`）
- **定位**：极简、沉静、有温度、适合长期阅读的个人知识空间（浅色暖纸底、克制强调色、舒适中文排版与行高、轻量边框、克制阴影与动效、高文字对比度、无后台管理系统感）。
- **必须统一定义并复用 CSS Variables Tokens**（并在 Tailwind 中引用，避免各页面硬编码散落色值）：
  - 表面与背景：`--bg-page`（暖纸底如 `#FAF8F5`）、`--bg-surface`（`#FFFFFF`）、`--bg-subtle`（`#F3EFE8`）、`--bg-intent`（暖琥珀意图底如 `#FDF6E7`）
  - 文字与边框：`--text-primary`（深墨 `#1F1E1C`）、`--text-secondary`（`#666159`）、`--text-muted`（`#8C857B`）、`--border-subtle`（`#E7E1D6`）、`--border-strong`（`#D4CBBF`）
  - 强调与状态：`--accent`（克制森绿或深青如 `#2A5C52`）、`--accent-hover`、`--status-success`、`--status-warning`、`--status-error`、`--status-processing`
  - 布局与交互：字号层级、中文正文行高（`1.7`）、圆角、轻阴影、可访问焦点环（`focus-visible`）与克制动效时长（`150ms`）。

### 5.2 四类 AI / 意图信息的严格视觉隔离（核心产品差异化）
前端在所有页面中必须用清晰的标签与视觉层级区分以下 4 类信息，**严禁混写或互相冒充**：
1. **`user_intent`（我的保存意图）**：暖色专属引用块（`IntentQuote`），明确标注「我当初为什么存它」；为空时自然隐藏或在详情页显示「保存时未填写意图」，**严禁用 `ai_inferred_use_case` 替代**。
2. **`reason_text`（今日推荐理由）**：独立可解释区块（`RecallReason`），仅附带接口真实返回的 `evidence_memories` 回溯链接（`EvidenceLink`）；为空时不展示证据区，**绝不编造数量、日期或记忆引用**。
3. **`ai_summary`（AI 摘要）**：标注「AI 摘要」的中性阅读块。
4. **`ai_inferred_use_case`（AI 推测用途）**：仅在详情页 AI 理解区标注「AI 推测用途」，视觉权重低于用户显式意图。

### 5.3 页面信息密度、布局架构与逐页功能契约

```text
App Shell（全局秒开，绝不被 AI 接口阻塞）
├── Top Nav: Brand | Today (/) | Inbox (/inbox) | Search (/search) | [+ 快速录入] | Health Pill
└── Main Viewport
    ├── / (Today Home — 独立双区异步加载)
    │   ├── Section A [低密度]: Today — 3 Memories Worth Revisiting（独立 Query / 局部骨架屏 / 失败重试）
    │   └── Section B [中高密度]: Knowledge Inbox 速览（独立 Query，立即可消化）
    ├── /inbox [中高密度]: 消费状态标签 + 处理状态筛选 + 列表行 + 失败重试/查看原因 + 分页
    ├── /search [高密度]: 语义/关键词混合搜索 + 筛选 + 命中片段 + 来源徽章 + 关联记忆
    └── /memories/[id] [深度阅读]: 主栏(标题/外链/IntentQuote/AI理解/FeedbackBar/安全Markdown正文) + 侧/底栏(RelatedMemoryList)
```

- **建议核心语义组件（`web/src/components/`）**：`AppShell`、`QuickCaptureModal`、`RecallCard`、`IntentQuote`、`RecallReason`、`EvidenceLink`、`FeedbackBar`、`ProcessingStatusBadge`、`MemoryRow`、`SearchResultCard`、`RelatedMemoryList`、`StateBlock`（封装 Empty / Error / Skeleton）。

#### 逐页明确功能契约（恢复并对齐 Rev 1 与 PRD 全部能力）
1. **首页 Today（`/`，`web/src/app/page.tsx`）**：
   - **Section A（Today — 3 Memories Worth Revisiting）**：调用 `GET /api/v1/recall/daily?limit=3`，展示生成时间、缓存标识（`今日缓存` / `刚生成`）与「换一批 / 刷新重现」按钮（`?limit=3&refresh=true`）；每张卡片展示排序号 `#1..#3`、标题（跳 `/memories/[id]`）、安全外链、收藏日期、标签、消费状态、`IntentQuote`、`RecallReason` + 真实 `EvidenceLink` 列表、以及携带 `recall_event_id` 的 5 种反馈按钮（含 `snooze` 3 天 / 7 天 / 14 天 / 自定义 `1..365` 天）。
   - **Section B（Knowledge Inbox 速览）**：独立调用 `GET /api/v1/memories?consumption_status=inbox&limit=10`，展示最新待消化条目、状态徽章、`user_intent` / `ai_summary`、快捷操作与「查看全部 Inbox →」入口。
2. **Knowledge Inbox（`/inbox`，`web/src/app/inbox/page.tsx`）**：
   - 按 `consumption_status` 切换：`待消化 (inbox)` / `已推迟 (snoozed)` / `已消化 (done)` / `已归档 (archived)` / `全部`；
   - 按 `processing_status` 筛选：`全部` / `处理中`（`pending`/`processing`）/ `已就绪 (ready)` / `失败 (failed)`；
   - 分页：基于 `GET /api/v1/memories` 直接返回 `MemoryView[]` 数组，使用 `limit`（默认 `20`）+ `offset`（通过请求 `limit + 1` 探测下一页）；
   - 每行展示标题、收藏时间、处理状态徽章、`user_intent`、`ai_summary`、标签与快捷反馈按钮；
   - **失败状态真实 Schema 对齐**：由于 `MemoryView` **不包含** `ingestion_job`，列表行对 `processing_status === "failed"` 展示失败徽章、「重试处理」按钮（`POST /api/v1/memories/{id}/retry`，正确处理 `202` 与 `409`）与「查看原因」入口（跳转详情或在用户明确点击展开时才按需请求 `GET /api/v1/memories/{id}`，**严禁对列表所有失败条目自动发起 N+1 详情请求**）。
3. **全局快速录入弹窗（`web/src/components/QuickCaptureModal.tsx`）— 必须完整支持 3 种录入模式**：
   - **模式 A：纯文本 / 闪记（`source_type: "web_note"`）**：必填非空正文（≤500,000 字符）、可选标题（≤512）、可选 `user_intent`（≤2000）；
   - **模式 B：网页链接 + 正文/摘录（`source_type: "web_url"`）**：必填合法 `http://` 或 `https://` 带主机名 URL（≤2048）、必填非空正文或摘录（满足后端 `CaptureInput.raw_content` 非空约束）、可选标题、可选 `user_intent`；界面明示“V1 不做服务端硬爬，完整网页一键采集请使用 Chrome 插件”；
   - **模式 C：Markdown / 文本文件导入（`source_type: "file_import"`）**：支持 `.md`、`.markdown`、`.txt` 浏览器端 `FileReader` 读取；校验空文件、读取失败与 500,000 字符上限；自动填充可编辑标题（源自文件名）与安全纯文本正文预览，支持可选 `user_intent`；
   - **统一提交与去重保守反馈**：提交 `POST /api/v1/captures`（提交中禁用按钮防重复提交），清晰处理 `202 Accepted`（已入队 + `/memories/[id]` 入口 + 失效 `memories` 列表）、`200 OK`（`deduplicated: true` 保守文案，见 §6.2）、`422` 参数校验错误、离线与超时；附一句克制隐私说明（若后端配置外部模型服务，内容将发往所配服务商）。
4. **Hybrid Search — Ask Your Memory（`/search`，`web/src/app/search/page.tsx`）**：
   - 搜索框支持自然语言模糊查询与关键词精确查询（回车提交），支持可选 `consumption_status` 多选筛选与 `tags` 筛选；
   - 调用 `POST /api/v1/search`，展示命中总数与结果列表；
   - 每条 `SearchHit` 展示：标题（跳详情）、收藏时间、`consumption_status`、安全外链、`match_sources` 徽章（`dense` / `sparse`）与融合分数、`user_intent`、`ai_summary`、`matched_snippet`（纯文本安全拆分高亮，严禁 `dangerouslySetInnerHTML`）、标签与可点击的 `related_memories`（展示 `relation_type` 与 `reason`）；
   - 优雅处理 0 命中空态与 `503 Embedding unavailable`。
5. **Memory Detail & Memory Graph（`/memories/[id]`，`web/src/app/memories/[id]/page.tsx`）**：
   - 调用 `GET /api/v1/memories/{id}`（含友好 `404` 空页）；
   - 展示标题、安全外链、收藏/交互时间、`consumption_status`、`processing_status`、`next_review_at`、标签；
   - **处理状态与异步建图语义对齐**：
     - `pending` / `processing`：展示处理中提示与有界轮询；
     - `failed`：基于 `MemoryDetail.ingestion_job` 展示脱敏失败原因（优雅兼容 `ingestion_job === null` 或 `last_error === null`）及「重试处理」按钮（处理 `202` 与 `409`）；
     - `ready`：核实 `backend/app/workers/ingestion_worker.py` 语义——`understand` 完成后即置 `ready` 并另行入队异步 `link` 任务，因此 `ready` **不代表全部关联建图已完成**；当 `related_memories` 暂时为空时自然降级提示（如“暂无关联记忆，后台关联发现可能仍在执行，稍后可刷新查看”），**绝不判定为失败**，支持按需刷新或重进详情获取新增关联。
   - **意图与 AI 理解分栏**：独立暖色 `IntentQuote` 原样展示 `user_intent`；AI 卡片展示 `ai_summary`、`ai_key_points` 与 `ai_inferred_use_case`；
   - **5 种反馈动作栏**：按 §6.3 矩阵执行并同步全局缓存；
   - **轻量安全正文阅读区**：安全渲染 `cleaned_markdown`（严禁 `dangerouslySetInnerHTML` 与重型富文本编辑器）；
   - **Memory Graph（`RelatedMemoryList`）**：展示双向 `related_memories`（方向、关系类型、强度、`reason`）并支持一键跳转对应记忆详情。

---

## 6. 前后端契约、AI 延迟隔离、差异化刷新与 5 种反馈状态矩阵

### 6.1 统一 Typed API Client（`web/src/lib/types.ts`、`web/src/lib/api.ts`、`web/src/lib/url.ts`）
- 后端基地址统一由 `process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000"` 读取（去尾斜杠、校验 `http/https`）。
- 统一 `ApiError`（包含 `status`、`detail`、`isTimeout`、`isNetworkError`），禁止暴露堆栈或密钥；设置明确超时（常规接口 `10s`，`GET /api/v1/recall/daily` 允许 `30s` 以覆盖 M4 真实模型 P95 ~10.11s 延迟）。
- **必须有单测守卫的严格契约规则**：
  1. **`FeedbackRequest`**（后端 `extra="forbid"` + `model_fields_set`）：
     - 非 `snooze` 动作（`open`/`done`/`not_useful`/`archive`）序列化 JSON 时**必须彻底省略** `snooze_days` 与 `snooze_until`（**严禁传 `null`**，否则触发 `422`）；
     - `snooze` 动作仅允许三选一：省略两字段（走后端默认 3 天）、正整数 `snooze_days`（`1..365`）、或带时区 ISO `snooze_until` 严格在 `(now, now + 365 days]` 内；严禁同时传两者；
     - 无 `recall_event_id` 时省略该字段。
  2. **`SearchRequest`**（后端 `extra="forbid"`）：`limit` 必须为 `1..50` 整数；空筛选条件省略而非传空数组或未知键。
  3. **`CaptureInput`**：`raw_content` 必填非空（≤500,000 字符）；`source_url` 若填写必须为带主机名的 `http://` 或 `https://`；空可选字段省略。
  4. **`isSafeHttpUrl(url)` & 渲染安全**：所有外部链接渲染前仅允许 `http:` / `https:` 且加 `target="_blank" rel="noopener noreferrer"`；全项目**严禁 `dangerouslySetInnerHTML`**。

### 6.2 AI 延迟、差异化刷新、跨日缓存与重复收藏策略
- **首页独立异步加载**：Today Recall 与 Inbox 使用独立 TanStack Query；Recall 慢（7~10s）或报错 `503` 时，App Shell、Inbox、Search、Quick Capture 完全可用。
- **按 Query 区分刷新策略（避免插件保存后 Inbox 过期，同时不误刷昂贵 LLM）**：

| Query | Query Key 建议 | 刷新与缓存策略 |
| :--- | :--- | :--- |
| **Today Recall** | `["recall", "daily", utcDateKey]` | `refetchOnWindowFocus: false`、`refetchOnReconnect: false`、`retry: false`；默认绝不传 `refresh=true`，仅用户手动点击「换一批」时调用 `?refresh=true` 并回填缓存 |
| **Knowledge Inbox / Lists** | `["memories", filters]` | `refetchOnWindowFocus: true`、`staleTime: 5_000`（纯 SQL 毫秒级查询，零 LLM 成本；从 Chrome 插件保存完切回 Web 标签页无需手动 F5 即可看到新收藏）；含 `pending`/`processing` 时启用有界轮询（每 `3s` 一次、最多 `20` 次，全终止后自动停止） |
| **Memory Detail** | `["memory", id]` | `pending`/`processing` 期间有界轮询（每 `3s`、最多 `20` 次）；`ready` 后允许 `refetchOnWindowFocus: true`（便于及时看到异步 `link` 新增关联） |
| **Hybrid Search** | `["search", params]` | `refetchOnWindowFocus: false`（避免切窗重复触发 Embedding 请求）；按用户提交或条件变化执行 |
| **Backend Health** | `["health"]` | 轻量检查，`refetchOnWindowFocus: true`、`staleTime: 30_000` |

- **Recall UTC 跨日处理（对齐后端 `_latest()` 的 UTC 日期边界）**：
  - 前端以当前 UTC 日期串 `utcDateKey = new Date().toISOString().slice(0, 10)` 作为 Today Query Key 维度；
  - 组件挂载或监听 `visibilitychange`（标签页切回可见）时检查当前 UTC 日期是否变化：同日不触发任何刷新（零额外 LLM 调用）；仅在跨过 UTC 00:00 后更新 `utcDateKey`，自然切换至新一日 Query Key 获取当日重现，避免浏览器常开永久停留在昨日缓存。
- **重复收藏保守文案（对齐 `backend/app/services/capture.py` 真实逻辑）**：
  - 后端去重时：若原 `user_intent` 为空且本次非空会补写，若原 `user_intent` 已有值则保留不覆盖，且 `CaptureResult` 不返回是否改写意图。
  - 因此 Web Quick Capture 与 Chrome Popup 收到 `200`（`deduplicated: true`）时，统一提示保守文案（如：**「该内容已收藏过。已有的保存意图不会被覆盖，可前往详情查看。」**），严禁向用户承诺本次新输入的意图一定已覆盖写入，同时提供详情页链接并按需失效 `["memory", memory_id]` 与 `["memories"]`。

### 6.3 五种反馈动作 UI 与数据一致性矩阵（严格对齐 `feedback.py` & `recall/__init__.py`）

> **防并发与失败保护**：对同一 `memory_id` 使用共享 mutation key（如 `["feedback", memoryId]`）结合 `useIsMutating` 防止跨按钮/跨视图并发重复提交；Mutation `retry: false`（对不可变反馈事件超时时不自动重发，改为失效详情/列表向后端核实真实状态）；失败时严禁保留假成功 UI。
> **Search 缓存零开销同步**：反馈成功后，通过 `queryClient.setQueriesData({ queryKey: ["search"] }, ...)` 原地更新命中项的 `consumption_status`（若当前搜索存在 `consumption_status` 筛选且新状态不再匹配则移除该命中），**不强制重跑历史搜索、零额外 Embedding 费用**。

| 动作 (`action`) | 请求载荷要点 | 后端真实状态变化 | 后端同日缓存 `_cached()` 真实行为 | 前端各视图同步行为 |
| :--- | :--- | :--- | :--- | :--- |
| **`open`** | `{ action: "open", recall_event_id? }`（省略 snooze 字段） | 若原为 `snoozed` 则恢复为 `inbox` 并清空 `next_review_at`；更新 `last_interacted_at` / `resurface_score` | 普通 `inbox`/到期 `snoozed` **保留**；**例外**：已过 30 天冷却期再次进入 Today 的 `done` 记忆因 `last_interacted_at >= shown` 会被 `_cached()` 剔除 | 导航进入 `/memories/[id]`；更新 Search/Detail/Inbox 缓存；若原卡为 `done` 态则同步从 Today 移除或静默失效（非 `refresh`）对齐后端 |
| **`snooze`** | `{ action: "snooze", recall_event_id?, snooze_days? \| snooze_until? }`（三选一） | `consumption_status = "snoozed"`，`next_review_at = until` | **立即从今日缓存剔除** | 从 Today 移除该卡；invalidate `memories` & `memoryDetail`；原地同步 `search` 缓存 |
| **`done`** | `{ action: "done", recall_event_id? }` | `consumption_status = "done"`，`next_review_at = now + 30d`（非永久归档） | **立即从今日缓存剔除**（进入 30 天冷却） | 从 Today 移除该卡；invalidate `memories` & `memoryDetail`；原地同步 `search` 缓存 |
| **`not_useful`** | `{ action: "not_useful", recall_event_id? }` | **`consumption_status` 不变**，仅扣减 `resurface_score` 并更新 `last_interacted_at` | 普通 `inbox`/到期 `snoozed` **保留在今日缓存**（直到次日或手动点「换一批」）；**例外**：已过 30 天冷却期的 `done` 记忆因 `last_interacted_at >= shown` 会被 `_cached()` 剔除 | 普通 `inbox` 卡片**绝不假删**（原地显示「已记录负反馈（下次刷新将降权）」并可引导点击「换一批」）；若该卡本身为 `done` 态则同步移除以与后端 `_cached()` 一致；更新 Detail 分数 |
| **`archive`** | `{ action: "archive", recall_event_id? }` | `consumption_status = "archived"`，`next_review_at = null`，`resurface_score = 0.0` | **立即从今日缓存剔除**（永不主动重现） | 从 Today 移除该卡；invalidate `memories` & `memoryDetail`；原地同步 `search` 缓存 |

### 6.4 冷启动与完整状态设计清单（12 种一等状态）
1. **全新用户（0 条记忆）**：Today 与 Inbox 展示温和引导空态 + 「立即录入第一条记忆」按钮与 Chrome 插件使用提示。
2. **少量记忆 / 刚收藏不足 3 天**：Today 返回 0 条属于**正常业务态**（非报错），温和说明「新收藏先留在 Inbox，沉淀几天或产生新关联后会自动重现」+ 跳转 Inbox。
3. **后台处理中（`pending` / `processing`）**：展示状态徽章与有界轮询进度，允许先阅读原文与意图。
4. **今日推荐不足 3 条（1~2 条）**：真实展示返回条数，**严禁伪造占位卡片凑 3 条**。
5. **今日推荐已全部处理（操作后变为 0 条）**：显示「今日回顾已完成」温和状态 + 「换一批」或查看 Inbox 入口。
6. **搜索 0 命中**：明确提示无匹配记忆，建议换用关键词或检查筛选条件。
7. **后端离线 / 网络超时**：顶部 Health Pill 提示离线；各区块展示局部可重试错误态，提示检查本地 `127.0.0.1:8000` 服务。
8. **模型或向量服务不可用（`503`）**：Search/Recall 展示局部降级提示（不崩整页、不影响 Inbox 阅读）。
9. **捕获处理失败（`failed`）**：Inbox 展示失败徽章、重试入口与「查看原因」；Detail 展示脱敏 `last_error` 与重试按钮。
10. **当前筛选收件箱为空**：区分「全部已清空」与「当前筛选无结果」。
11. **单条记忆缺少可选字段**：无 `canonical_url` / `user_intent` / `ai_summary` / `tags` / `related_memories` / `evidence_memories` 时自然降级隐藏，不显示 `null`/`undefined` 或空占位壳。
12. **404 不存在记忆**：`/memories/[id]` 展示友好 404 页与返回首页链接。

---

## 7. Chrome Manifest V3 端侧捕获插件（`extension/`，High Risk）

> **目录清洁要求**：`extension/` 内**严禁存在 `node_modules/`**，Chrome `chrome://extensions` 可直接「加载已解压的扩展程序」指向 `extension/`。目录建议：`manifest.json`、`icons/`、`src/background.js`、`src/extractor.js`、`src/api.js`、`src/popup.html`、`src/popup.css`、`src/popup.js`。插件自动化单测由 `web/` 的 Vitest 统一执行。

1. **最小权限与严格对齐的本机目标边界（`extension/manifest.json` + `src/api.js`）**：
   - `manifest_version: 3`
   - `permissions`: **仅允许** `["activeTab", "scripting", "storage"]`
   - `host_permissions`: **仅允许本机回环后端** `["http://127.0.0.1:8000/*", "http://localhost:8000/*"]`（**严禁** `<all_urls>`、`http://*/*`、`https://*/*`、`tabs`、`cookies`、`history`、`webRequest`）
   - `background`: `{ "service_worker": "src/background.js", "type": "module" }`
   - `action.default_popup`: `"src/popup.html"`；`commands._execute_action` 快捷键 `Alt+S`；提供简洁 PNG 图标。
   - **应用层 Base URL 白名单与 Manifest 严格一致**：
     - `apiBaseUrl` 默认 `http://127.0.0.1:8000`，通过标准 `new URL()` 严格校验仅允许完整 origin 为 `http://127.0.0.1:8000` 或 `http://localhost:8000`（拒绝任意非预期协议、主机、端口、用户名密码、非根路径、查询参数或片段）；
     - `webBaseUrl` 默认 `http://localhost:3000`，仅允许完整 origin 为 `http://localhost:3000` 或 `http://127.0.0.1:3000`（同上严格校验）；
     - **不因设置功能而扩大 `host_permissions`**。
2. **Service Worker 提交与可靠性边界（`extension/src/background.js`）**：
   - 监听 `chrome.runtime.onMessage` 的 `SAVE_CAPTURE` 消息（校验发送方来自本扩展，拒绝网页内容或不可信消息指定请求目标）；
   - 执行前独立校验存储中的 `apiBaseUrl` 符合允许的回环 origin，仅调用固定路径 `${apiBaseUrl}/api/v1/captures`，并设置 `redirect: "error"` 防止非预期重定向绕过本机目标约束；
   - **可靠性边界声明**：已成功交付给 Service Worker 的请求在关闭 Popup 后应继续完成（须经真实浏览器验证）；但保留对网络失败、请求超时及 Worker 意外终止的失败语义，不宣称无条件可靠投递，本轮不引入复杂离线队列。
3. **端侧 DOM / 选区优先抽取与 URL 隐私清洗（`extension/src/extractor.js`，带 `// @ts-check`）**：
   - **URL 安全校验与敏感参数清洗**：
     - 仅允许 `http:` / `https:`；对 `chrome://`、`chrome-extension://`、`about:`、`file://`、`javascript:` 等直接返回友好不支持提示，不注入脚本；
     - 保存前使用 `new URL()` 清洗 `source_url`：移除 `username`/`password`、移除明显敏感查询参数（如不区分大小写的 `token`、`access_token`、`id_token`、`refresh_token`、`auth`、`api_key`、`apikey`、`key`、`secret`、`sig`、`signature`、`session`、`session_id`、`code`、`password`、`passwd`、`jwt`、`credential`、`x-amz-signature`、`x-amz-security-token` 等）与明显含令牌的 hash 片段（如 `#access_token=` / `#token=`），同时**保留正常业务查询参数**（如 `?id=`、`?v=`、`?q=`）与常规页面锚点，并截断至 `2048` 字符以内。
   - **抽取优先级与隐私保护**：
     1. 优先检查 `window.getSelection()`：若选区有效且不源自敏感输入控件（如 `<input type="password">`、`<input>`/`<textarea>`），使用选区文本（`metadata.capture_mode = "selection"`）；
     2. 否则在**克隆节点**（绝不修改宿主页面实时 DOM）按优先级提取主正文容器：`#js_content`（公众号）、`.Post-RichText` / `.RichContent-inner`（知乎）、`#detail-desc` / `.note-content`（小红书）、`article`、`main`、`[role="main"]`，兜底 `document.body`；
     3. 移除非正文、隐藏与敏感表单节点（`script`, `style`, `noscript`, `svg`, `nav`, `footer`, `aside`, `iframe`, `input`, `textarea`, `select`, `form`, `[hidden]`, `[aria-hidden="true"]`），规范化空行并截断至 `500_000` 字符以内（记录 `metadata.truncated`）；
     4. 返回 `{ source_type: "chrome_ext", source_url, raw_title, raw_content, metadata: { domain, capture_mode, truncated } }`，**严禁采集 Cookie、localStorage、密码或 Token**。
4. **极简 Popup 交互（`extension/src/popup.*`）**：
   - 打开即自动对当前活动标签页执行端侧抽取，展示标题、域名、模式徽章（`选区` / `正文`）与字符数；
   - 可选输入框「我为什么存它？（可选）」（≤2000 字）+ 「一键保存」（支持 `Cmd/Ctrl + Enter`，提交中防重复点击）；
   - 清晰展示 `202`（已入队 + 安全打开 Web 详情页链接）、`200`（`deduplicated: true` 保守去重提示，见 §6.2）与离线/超时/报错提示（不泄露正文或意图到控制台日志或错误详情）；
   - 折叠设置区允许在受控本机白名单内切换 `apiBaseUrl` 与 `webBaseUrl`（存于 `chrome.storage.local`），附克制隐私边界提示；
   - **XSS 防护**：全部 DOM 更新使用 `textContent` / 安全元素构造，**严禁 `innerHTML`**；严禁硬编码 API Key。

---

## 8. 推荐内部 TDD 实现顺序（单 Spec 分步推进）

1. **Step 1**：FastAPI 精确白名单 CORS + `backend/tests/test_cors.py`（先跑绿后端双维度回归）。
2. **Step 2**：初始化 `web/`（Next.js App Router + TS + Tailwind + Design Tokens + TanStack Query + `lucide-react` + Vitest/RTL）与 Typed API Client + 契约单测。
3. **Step 3**：Chrome MV3 插件（`manifest.json` + `extractor.js` + `api.js` + `background.js` + `popup.*`）+ 多站点 Fixture 抽取/URL 隐私清洗/SW 单测 + Web 3 模式 `QuickCaptureModal` 及测试。
4. **Step 4**：`/inbox`（双维度筛选/分页/有界轮询/失败重试与按需查原因）与 `/memories/[id]`（详情 + 四类信息分栏 + 安全 Markdown + `RelatedMemoryList` + `ready`/异步 `link` 语义 + 5 反馈闭环）。
5. **Step 5**：`/search`（混合语义搜索 + 安全片段高亮 + 关联记忆 + Search 缓存零开销同步）与 `/`（Today Resurface 独立异步加载 + UTC 跨日键 + 5 反馈矩阵 + Inbox 速览 + 差异化聚焦刷新）。
6. **Step 6**：可选补充 `backend/tests/seed_e2e.py`（仅面向隔离 Schema/测试库），执行全量自动化检验（后端双维度 pytest/ruff + 前端 typecheck/lint/test/build）并撰写 `docs/handoffs/005-handoff.md`。

---

## 9. 分级验收标准（Acceptance Criteria）

### P0（一票否决：必须全部满足）
- [ ] **AC-P0-1（分支、权限与信任根纪律）**：全部提交位于独立分支 `spec/005-web-and-extension`；`git diff main...HEAD -- evals/ AGENTS.md REVIEW.md docs/PRD.md docs/ARCHITECTURE.md docs/PROGRESS.md` 为空；后端仅改动 `config.py`、`main.py` 与新增 `tests/test_cors.py`（及可选隔离测试夹具 `tests/seed_e2e.py`）；未改动 `.env` 与 `reusable_ai_product_workflow.md`。
- [ ] **AC-P0-2（后端精确 CORS 白名单与零回归）**：默认仅放行 `localhost:3000` / `127.0.0.1:3000`，拒绝非法/通配符配置，验证非授权来源预检被拒、普通请求不返回 `Access-Control-Allow-Origin`、`allow_credentials=False`；`backend/` 下 `ruff check`、`ruff format --check` 与 `EMBEDDING_DIM=1536` / `EMBEDDING_DIM=8` 全量 `pytest`（151 原测试 + 新增 CORS 测试）全绿。
- [ ] **AC-P0-3（严格契约与 5 种反馈状态一致）**：单测验证非 `snooze` 动作绝不传 `snooze_days: null` / `snooze_until: null`，`snooze` 天数 `1..365` / 时间范围合法；组件测试覆盖 5 反馈动作（含普通 `inbox` 条目 `not_useful` 不假删、冷却结束 `done` 记忆边界处理、`snooze`/`done`/`archive` 同步 Today/Inbox/Detail/Search 缓存、提交中防跨视图重复点击、失败不保留假成功状态）。
- [ ] **AC-P0-4（四类信息隔离、零幻觉与 AI 延迟隔离）**：`user_intent`、`ai_summary`、`ai_inferred_use_case`、`reason_text` 视觉严格分离；空 `user_intent` 不由 AI 冒充；空 `evidence_memories` 不伪造证据；Today 与 Inbox 独立异步加载，Recall 慢/失败不阻塞页面，默认复用同日缓存不自动 `refresh=true`，支持 UTC 跨日键切换。
- [ ] **AC-P0-5（Chrome MV3 最小权限、统一目标边界、URL 隐私清洗与 XSS 防护）**：`extension/manifest.json` 仅申请 `["activeTab", "scripting", "storage"]` 与回环 `host_permissions`（无 `<all_urls>` / 敏感权限）；应用层 `apiBaseUrl`/`webBaseUrl` 与 Manifest 回环边界严格一致，Service Worker 独立校验目标、仅请求 `/api/v1/captures` 且 `redirect: "error"`；`source_url` 清洗敏感凭证参数/片段同时保留正常查询参数，不采集敏感表单；`extension/` 无 `node_modules`；全项目无 `dangerouslySetInnerHTML`、Popup 无 `innerHTML`、全部外链经 `isSafeHttpUrl` 校验、无硬编码密钥。
- [ ] **AC-P0-6（全量构建与自动化测试绿灯）**：`web/` 下 `npm run typecheck`（含插件 `// @ts-check`）、`npm run lint`、`npm run test`（Web API/契约/组件 + Extension 抽取/隐私清洗/SW 单测）与 `npm run build` 全部退出码 `0`。
- [ ] **AC-P0-7（Web 核心功能完整性）**：完整实现并经测试覆盖：① `/` Today Resurface + Inbox 速览；② `/inbox` 消费/处理状态筛选、分页、失败重试与按需查原因；③ `/search` 混合查询、筛选、安全匹配片段与关联记忆；④ `/memories/[id]` 意图/AI 分离、安全正文、关联回溯（兼容异步 `link`）与反馈闭环；⑤ `QuickCaptureModal` 全部 3 种录入模式（`web_note`、`web_url`、`file_import`）及 200 去重保守提示（覆盖原意图为空/非空两种测试场景）。

### P1（重要体验与质量要求）
- [ ] **AC-P1-1（轻量设计系统与差异化密度）**：统一复用 `globals.css` Design Tokens，5 个视图按任务采用差异化信息密度，桌面端与常见宽度无布局溢出、长标题/长 URL/中英文混排正常。
- [ ] **AC-P1-2（完整冷启动、差异化刷新、有界轮询与基础可访问性）**：覆盖 §6.4 全部 12 种空态/异常态；Inbox 支持窗口聚焦刷新过期数据而 Today Recall 不因聚焦触发 LLM；`pending`/`processing` 有界轮询并在终止状态停止；关键按钮与表单具备清晰 label、`focus-visible` 焦点环及弹窗 Esc 关闭。
- [ ] **AC-P1-3（多站点 Fixture 抽取与隐私清洗单测）**：覆盖 GitHub、博客、知乎、公众号 `#js_content`、选区优先、密码/表单输入过滤、空正文、超长截断、`chrome://` 受限 URL 与敏感查询参数清洗。

### P2（可记录延后项，不作为本轮 Blocker）
- Playwright Chromium 扩展全自动 E2E 套件（规划为按需后续 `Spec 006`）。
- 真实多站点大样本自动化抽取基准库、多次保存意图版本历史、深色模式切换与 V1.5 浏览器侧边栏/MCP。

---

## 10. 验收命令、隔离 E2E 数据准备与分层验收清单

### 10.1 自动化检验命令（Agent B 交付前必须全部跑绿）
```bash
# 1. 后端验证（在 backend/ 目录，使用 backend/.venv）
ruff check . && ruff format --check .
EMBEDDING_DIM=1536 pytest
EMBEDDING_DIM=8 pytest

# 2. Web 与插件验证（在 web/ 目录）
npm run typecheck
npm run lint
npm run test
npm run build
```

### 10.2 可复现的隔离端到端验收数据准备（解决 `recall_min_age_days = 3` 前提）
> 核实 `backend/app/core/config.py` 与 `backend/app/services/recall/ranking.py`：`recall_min_age_days = 3`、`recall_recent_window_days = 7`、`recall_min_score = 0.15`。全新库当天刚收藏的普通记忆默认不进入每日重现，因此人工 E2E 必须分**冷启动**与**历史数据**两个隔离场景验收，绝不修改生产排序规则或污染用户真实库。

- **隔离运行环境**：在同一 Docker Postgres 中创建隔离 Schema（如 `e2e_m5`）或隔离测试库（如 `memory_e2e`），通过共享环境变量 `DATABASE_URL`（例如附加 `?options=-csearch_path%3De2e_m5%2Cpublic`）与 `USE_FAKE_PROVIDERS=true`（离线确定性验收；真实模型联调再切回真实 Provider）启动同一对 FastAPI 与 Worker：
  1. 启动前核对目标库 `alembic upgrade head` 与 `EMBEDDING_DIM` 一致；
  2. 验收结束后删除隔离 Schema（`DROP SCHEMA e2e_m5 CASCADE`）或隔离测试库，确保零污染。
- **场景 A（冷启动验证）**：在空隔离 Schema 中启动全链路，验证 0 条记忆空态 → 首次通过插件/Web 收藏进入 Inbox → 处理完成后 Today 正常返回空态（绝不伪造卡片）。
- **场景 B（确定性历史召回与反馈验证）**：通过隔离夹具脚本（可选 `backend/tests/seed_e2e.py`，强制拒绝指向默认 `public`/`memory` 真实库，仅在隔离测试环境执行，使用 Fake Provider 跑通真实 `understand`/`embed`/`link` 管道后调整时间戳）准备覆盖以下状态的确定性数据：
  - 10~20 天前带显式 `user_intent` 的多条历史 `inbox` 记忆（满足 `age >= 3d` 与评分门槛）；
  - 最近 1~3 天与上述历史记忆主题相关的 `inbox` 记忆（用于真实 `evidence_memories` 回溯）；
  - 已到期 `snoozed`（`next_review_at <= now`）与未到期 `snoozed`（`next_review_at > now`）各 1 条；
  - `archived` 记忆 1 条；
  - 冷却期内 `done`（`< 30d`）与已过冷却期 `done`（`> 30d`）各 1 条；
  - `failed` 处理任务记忆 1 条（用于重试验证）；
  - 同日缓存隔离：验证新场景或重测推荐生成时使用 `?refresh=true` 或重新初始化隔离 Schema；5 种反馈动作分别作用于**独立条目或独立测试轮次**（避免中途将同一张卡片移出 Today 导致后续动作无法测试）。

### 10.3 分层人工验收门禁（合并回 `main` 前由 Agent A 与人类共同执行并记录结果）

#### Layer A：M5 核心功能验收（`v0.5.0-spec005` 必要合并门禁）
启动：`docker compose up -d` → 目标隔离环境 `uvicorn app.main:app --host 127.0.0.1 --port 8000` → `python -m app.workers.ingestion_worker` → `npm --prefix web run dev` → Chrome 加载 `extension/`：
1. **E2E-01（端侧捕获、意图保真与跨页自动刷新）**：先打开 Web Inbox（确保无 `pending`/`processing`），切到 5+ 个真实网页（GitHub / 技术博客 / 知乎 / 已打开公众号 / 选区模式 / `chrome://` 受限页），验证受限页友好拦截、有效页保存并快速关窗不丢请求；切回原 Web Inbox 标签页，验证**无需手动 F5** 即自动出现新收藏且 `user_intent` 逐字一致，同时未触发 Today Recall 强制刷新。
2. **E2E-02（异步理解 + 混合搜索）**：观察条目自动从 `pending/processing` 变为 `ready`，在 `/search` 执行自然语言搜索，验证命中片段、`user_intent`、AI 摘要与关联记忆跳转。
3. **E2E-03（每日主动重现与证据回溯，基于场景 B）**：确认 `/` 顶部 Today 与下方 Inbox 独立加载；验证推荐理由、真实证据链接回溯与无幻觉展示；验证冷启动场景 A 空态不伪造卡片。
4. **E2E-04（5 反馈闭环与跨视图持久化，基于场景 B 独立条目）**：分别在独立条目上执行 `open`、`snooze`、`done`、`not_useful`、`archive`，验证即时状态、Search/Inbox/Detail 同步及刷新页面后的持久化结果（重点验证普通 `inbox` 的 `not_useful` 不假删，而 `snooze`/`done`/`archive` 同步移出 Today）。
5. **E2E-05（异常、去重与恢复）**：验证重复收藏 `200 deduplicated` 保守提示（原意图为空与非空两种情形）、失败任务重试、以及停后端后的离线提示与恢复重试。

#### Layer B：V1 PRD 量化指标验证（客观记录，严禁虚报达标）
- 对照 `docs/PRD.md` §5（主流网页正文抽取完整率 ≥95%、Capture API 响应 P95 <300ms），验收报告中必须**分开记录 4 组独立计时与样本信息**（注明测试环境与模型配置）：
  1. 端侧 DOM 正文抽取耗时；
  2. `POST /api/v1/captures` 接口请求至响应耗时（样本数与 P95 计算值）；
  3. 用户点击保存到看到保存结果的端到端感知耗时；
  4. 后台异步 `understand` + `link` 处理耗时。
- 记录真实网页样本清单（来源类别、是否有缺失正文/噪音/截断）及抽取完整率计算口径；**若 M5 人工样本数尚不足以在统计学上证明 ≥95% 跨平台抽取完整率或 P95 指标，验收报告必须如实标注“尚未充分验证”，绝不以少量冒烟样本或单测通过替代 PRD 量化达标结论**，也不得降低或修改 PRD 指标。

### 10.4 Handoff 交付单
在 `spec/005-web-and-extension` 分支写入 `docs/handoffs/005-handoff.md`（按 `docs/DEV_FRAMEWORK.md` 模板，含 commit 范围、改动文件清单、AC-P0 / AC-P1 逐项自查、全部自动化命令实测结果、隔离 E2E 联调步骤与任何偏离/风险说明）。
