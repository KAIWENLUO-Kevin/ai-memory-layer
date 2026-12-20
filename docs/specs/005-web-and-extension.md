# Spec 005: Next.js Web 主应用 + Chrome Manifest V3 端侧捕获插件（V1 MVP 收官）

- **所属里程碑**: M5（V1 MVP 端到端闭环收官）
- **Git 分支（铁律）**: 必须从最新 `main` 切出独立分支 **`spec/005-web-and-extension`** 开发与提交，**严禁直接 commit 到 `main`**
- **风险等级**: **High**（触及 FastAPI CORS 跨域安全边界与 `extension/manifest.json` 浏览器权限边界 → 验收走 `Deep` 3 视角并行审查 + 核实去噪；`web/src/**` 与 `extension/src/**` 覆盖功能、契约、状态一致性与安全审查）
- **状态**: Ready for Dev（Rev 2：已纳入 AI 延迟隔离、TanStack Query 状态一致、轻量设计系统、精确 CORS 安全收紧、MV3 Service Worker 防断流与 P0/P1/P2 分级）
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
| **服务端状态管理** | **TanStack Query (`@tanstack/react-query`)** + React 原生局部状态 | 极轻解决多视图共享 Memory 的缓存同步、请求去重、防 `refetchOnWindowFocus` 误刷 LLM、防重复提交与失败回滚 |
| **无样式交互原语** | 优先轻量语义组件 + 键盘/焦点可访问性；仅在 Modal/Popover 有需要时按需引入单个无样式原语（如 `@radix-ui/react-dialog`），禁止全套重型 UI 封装 | 避免过度抽象，同时保证弹窗 Esc 关闭与焦点管理可靠 |
| **Chrome 插件形态** | Manifest V3 + 原生 ES Module + JSDoc `// @ts-check`（纳入 `tsc --noEmit` 类型检查）+ 极简 Service Worker（`background.js`） | `<300` 行零构建直出、`extension/` 零 `node_modules` 可直接 Load Unpacked；Service Worker 防止关闭 Popup 时中断 `fetch` |
| **前后端通信与安全** | Next.js (`localhost:3000`) 直连 FastAPI (`127.0.0.1:8000`)；FastAPI 仅允许显式白名单来源；插件声明最窄回环 `host_permissions` | 绝不放行任意 `chrome-extension://` 正则（防止本机其他恶意扩展读取无鉴权本地知识库），也绝不申请 `<all_urls>` |
| **测试策略** | Vitest + React Testing Library + `tsc` + ESLint + `next build` + Python `pytest`/`ruff` + 真实浏览器人工 E2E 验收清单 | 保持单 Spec 体量可控在 3 轮审查内收敛；Playwright 自动化浏览器套件按需延后至独立 `Spec 006` |

---

## 3. 范围边界与允许修改文件

### 3.1 允许 Agent B 修改 / 新增的文件范围
- **后端（严格最小化）**：`backend/app/core/config.py`、`backend/app/main.py`、`backend/tests/test_cors.py`
- **前端与插件**：`web/**`（新建）、`extension/**`（新建，且**严禁在 `extension/` 内生成 `node_modules/`**）
- **根配置最小补充**：`.env.example`（仅补充 `CORS_ALLOW_ORIGINS` 示例注释）、`.gitignore`（仅追加前端构建/依赖忽略项）
- **交付单**：`docs/handoffs/005-handoff.md`

### 3.2 Out of Scope 与红线（严禁触碰）
- **严禁修改受保护文件与可信根**：`AGENTS.md`、`REVIEW.md`、`docs/PRD.md`、`docs/ARCHITECTURE.md`、`docs/PROGRESS.md`、`evals/**`、根目录 `.env`、根目录未追踪的 `reusable_ai_product_workflow.md`。
- **严禁直接 commit 到 `main` 分支**（全部提交必须在 `spec/005-web-and-extension`）。
- **严禁触碰后端核心业务**：不得修改 Alembic 迁移、`backend/app/models/**`、`backend/app/services/**`、`backend/app/workers/**`、`backend/app/evals/**`、`backend/app/api/v1/routes.py`。
- **严守 PRD Anti-Goals**：不做 Redux、GraphQL、独立 BFF、多用户登录/OAuth、团队协作、商业化计费、重型富文本编辑器、3D/复杂图谱引擎（Memory Graph 采用可解释关联列表即可）、服务端硬爬国内平台、V1.5 浏览器侧边栏主动推送或 MCP Server。

---

## 4. 后端最小适配：FastAPI CORS 精确白名单（High Risk）

1. **配置项（`backend/app/core/config.py`）**：
   - 新增 `cors_allow_origins: list[str]`，默认值严格为 `["http://localhost:3000", "http://127.0.0.1:3000"]`。
   - 支持 `.env` 中传入 JSON 数组或逗号分隔字符串（自动去空白与空项）。
   - **强校验规则**：
     - 严禁包含 `"*"`（直接抛出 `ValueError`）；
     - 每一项必须为合法源（`http://<host>[:port]`、`https://<host>[:port]`，或用户显式配置的**单个精确扩展 ID** `chrome-extension://<32位a-p字符>`，不含路径尾部斜杠与通配符）。
   - **不默认启用宽泛正则放行全部 `chrome-extension://`**：避免本机其他第三方扩展跨源读取无鉴权本地记忆库。
2. **中间件（`backend/app/main.py`）**：
   - 挂载 `CORSMiddleware`：
     - `allow_origins=settings.cors_allow_origins`
     - `allow_credentials=False`（V1 无 Cookie 鉴权，禁止与任何宽泛来源组合）
     - `allow_methods=["GET", "POST", "OPTIONS"]`
     - `allow_headers=["Content-Type", "Accept"]`
3. **部署安全边界声明**：
   - V1 定位为**本机个人使用（默认监听 `127.0.0.1`、无用户鉴权）**，CORS 仅限制浏览器跨源脚本访问，**不等同于身份认证**，不得直接将本配置暴露至公网。
4. **单测（`backend/tests/test_cors.py`）**：
   - 允许 `http://localhost:3000`、`http://127.0.0.1:3000` 及显式配置的单个 `chrome-extension://<32-char>`，且响应不包含 `Access-Control-Allow-Credentials: true`；
   - 拒绝 `https://evil.example.com`、未配置端口 `http://localhost:3001`、以及未显式配置的任意 `chrome-extension://aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa`；
   - 校验 `Settings(cors_allow_origins=["*"])`、带通配符/非法 scheme 或带 path 的 origin 被拒绝，逗号分隔字符串解析正确。

---

## 5. 轻量统一设计系统与信息架构（Web `web/`）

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

### 5.3 页面信息密度与布局架构

```text
App Shell（全局秒开，绝不被 AI 接口阻塞）
├── Top Nav: Brand | Today (/) | Inbox (/inbox) | Search (/search) | [+ 快速录入] | Health Pill
└── Main Viewport
    ├── / (Today Home — 独立双区异步加载)
    │   ├── Section A [低密度]: Today — 3 Memories Worth Revisiting（独立 Query / 局部骨架屏 / 失败重试）
    │   └── Section B [中高密度]: Knowledge Inbox 速览（独立 Query，立即可消化）
    ├── /inbox [中高密度]: 状态标签筛选 + 处理状态筛选 + 列表行 + 失败重试 + 分页
    ├── /search [高密度]: 语义/关键词混合搜索 + 筛选 + 命中片段 + 来源徽章 + 关联记忆
    └── /memories/[id] [深度阅读]: 主栏(标题/外链/IntentQuote/AI理解/FeedbackBar/安全Markdown正文) + 侧/底栏(RelatedMemoryList)
```

- **建议核心语义组件（`web/src/components/`）**：`AppShell`、`QuickCaptureModal`、`RecallCard`、`IntentQuote`、`RecallReason`、`EvidenceLink`、`FeedbackBar`、`ProcessingStatusBadge`、`MemoryRow`、`SearchResultCard`、`RelatedMemoryList`、`StateBlock`（封装 Empty / Error / Skeleton）。

---

## 6. 前后端契约、AI 延迟隔离与 5 种反馈状态矩阵

### 6.1 统一 Typed API Client（`web/src/lib/types.ts`、`web/src/lib/api.ts`、`web/src/lib/url.ts`）
- 后端基地址统一由 `process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000"` 读取（去除尾斜杠、校验 `http/https`）。
- 统一 `ApiError`（包含 `status`、`detail`、`isTimeout`、`isNetworkError`），禁止暴露堆栈或密钥；设置合理请求超时（普通接口 `10s`，`GET /api/v1/recall/daily` 允许 `30s` 以覆盖真实 LLM P95 ~10s 延迟）。
- **必须有单测守卫的严格契约规则**：
  1. **`FeedbackRequest`**（后端 `extra="forbid"` + `model_fields_set`）：
     - 非 `snooze` 动作（`open`/`done`/`not_useful`/`archive`）序列化 JSON 时**必须彻底省略** `snooze_days` 与 `snooze_until`（**严禁传 `null`**，否则触发 `422`）；
     - `snooze` 动作仅允许三选一：省略两字段（走后端默认 3 天）、正整数 `snooze_days`（`1..365`）、或带时区 ISO `snooze_until` 严格在 `(now, now + 365 days]` 内；严禁同时传两者；
     - 无 `recall_event_id` 时省略该字段。
  2. **`SearchRequest`**（后端 `extra="forbid"`）：`limit` 必须为 `1..50` 整数；空筛选条件省略而非传空数组或未知键。
  3. **`CaptureInput`**：`raw_content` 必填非空（≤500,000 字符）；`source_url` 若填写必须为带主机名的 `http://` 或 `https://`；空可选字段省略。
  4. **`isSafeHttpUrl(url)` & 渲染安全**：所有外部链接渲染前仅允许 `http:` / `https:` 且加 `target="_blank" rel="noopener noreferrer"`；全项目**严禁 `dangerouslySetInnerHTML`**（Markdown 与搜索片段高亮均采用纯文本安全拆分或无 `rehype-raw` 的安全渲染）。

### 6.2 AI 延迟、缓存与异步处理策略（对齐 M4 真实基线）
- **首页独立异步加载**：Today Recall（`GET /api/v1/recall/daily?limit=3`）与 Inbox（`GET /api/v1/memories?consumption_status=inbox&limit=10`）分别使用独立 TanStack Query；Recall 耗时 7~10s 或报错 `503` 时，App Shell、Inbox、Search、Quick Capture 必须完全可用。
- **充分复用后端同日缓存**：
  - TanStack Query 全局设置 `refetchOnWindowFocus: false`、`retry: false`（对写操作 Mutation 禁止自动重试；读操作最多 1 次轻量重试，Recall 不自动重试避免重复烧 LLM）；
  - 默认绝不传 `refresh=true`；仅用户明确点击「换一批 / 刷新重现」按钮时发起一次 `refresh=true` 并将返回结果写入 `["recall", "daily"]` 缓存。
- **异步捕获与有界轮询**：
  - `POST /api/v1/captures` 返回 `202` 时提示「已保存，正在后台理解与建图」并附 `/memories/[id]` 链接；返回 `200`（`deduplicated: true`）提示「该内容已收藏过」；
  - 当 Inbox 列表或 Memory Detail 中存在 `processing_status` 为 `pending`/`processing` 的记忆时，启用**有界轮询**（如每 `3s` 刷新一次，最多 `20` 次；全部进入 `ready`/`failed` 后立即停止）；
  - `failed` 状态展示脱敏后的 `ingestion_job.last_error` 与「重试处理」按钮（调用 `POST /api/v1/memories/{id}/retry`，正确处理 `202` 与 `409`）。

### 6.3 五种反馈动作 UI 与数据一致性矩阵（严格对齐后端 `feedback.py` & `recall/__init__.py`）

> 反馈请求提交期间对应按钮进入 `pending` 态防双击重复写入；请求失败时不得保留错误的成功 UI 状态，需展示明确错误提示并保持真实状态。

| 动作 (`action`) | 请求载荷要点 | 后端真实状态变化 | 后端同日缓存 `_cached()` 行为 | 前端各视图同步行为 |
| :--- | :--- | :--- | :--- | :--- |
| **`open`** | `{ action: "open", recall_event_id? }`（省略 snooze 字段） | 若原为 `snoozed` 则恢复为 `inbox` 并清空 `next_review_at`；其余状态不变；更新 `last_interacted_at` / `resurface_score` | **保留在今日缓存中** | 记录正向信号并进入 `/memories/[id]`；invalidate `memories` & `memoryDetail`；**不重刷 LLM** |
| **`snooze`** | `{ action: "snooze", recall_event_id?, snooze_days? \| snooze_until? }`（三选一，支持 3天/7天/14天/自定义 `1..365` 天） | `consumption_status = "snoozed"`，`next_review_at = until` | **立即从今日缓存剔除** | 从 Today 缓存列表移除该卡；invalidate `memories` & `memoryDetail`（移出 Inbox 进入 Snoozed） |
| **`done`** | `{ action: "done", recall_event_id? }` | `consumption_status = "done"`，`next_review_at = now + 30d`（非永久归档） | **立即从今日缓存剔除**（30 天冷却） | 从 Today 缓存列表移除该卡；invalidate `memories` & `memoryDetail`（移出 Inbox 进入 Done） |
| **`not_useful`** | `{ action: "not_useful", recall_event_id? }` | **`consumption_status` 不变**，仅施加负向权重降低 `resurface_score` | **仍在今日缓存中**（直到次日或手动点「换一批 `refresh=true`」） | **不得假删卡片**（否则刷新重现不一致）；原地显示「已记录负反馈（下次刷新将降权）」并可引导点击顶部「换一批」；更新 Detail 分数 |
| **`archive`** | `{ action: "archive", recall_event_id? }` | `consumption_status = "archived"`，`next_review_at = null`，`resurface_score = 0.0` | **立即从今日缓存剔除**（永不主动重现） | 从 Today 缓存列表移除该卡；invalidate `memories` & `memoryDetail`（移出 Inbox 进入 Archived） |

### 6.4 冷启动与完整状态设计清单（12 种一等状态）
所有以下状态必须具备清晰、无虚假数据的 UI 呈现：
1. **全新用户（0 条记忆）**：Today 与 Inbox 展示温和引导空态 + 「立即录入第一条记忆」按钮与 Chrome 插件使用提示。
2. **少量记忆 / 刚收藏不足 3 天**：Today 返回 0 条属于**正常业务态**（非报错），温和说明「新收藏先留在 Inbox，沉淀几天或产生新关联后会自动重现」+ 跳转 Inbox。
3. **后台处理中（`pending` / `processing`）**：展示状态徽章与有界轮询进度，允许先阅读原文与意图。
4. **今日推荐不足 3 条（1~2 条）**：真实展示返回条数，**严禁伪造占位卡片凑 3 条**。
5. **今日推荐已全部处理（操作后变为 0 条）**：显示「今日回顾已完成」温和状态 + 「换一批」或查看 Inbox 入口。
6. **搜索 0 命中**：明确提示无匹配记忆，建议换用关键词或检查筛选条件。
7. **后端离线 / 网络超时**：顶部 Health Pill 提示离线；各区块展示局部可重试错误态，提示检查本地 `127.0.0.1:8000` 服务。
8. **模型或向量服务不可用（`503`）**：Search/Recall 展示局部降级提示（不崩整页、不影响 Inbox 阅读）。
9. **捕获处理失败（`failed`）**：Inbox 与 Detail 展示失败原因并提供「重试处理」按钮。
10. **当前筛选收件箱为空**：区分「全部已清空」与「当前筛选无结果」。
11. **单条记忆缺少可选字段**：无 `canonical_url` / `user_intent` / `ai_summary` / `tags` / `related_memories` / `evidence_memories` 时自然降级隐藏，不显示 `null`/`undefined` 或空占位壳。
12. **404 不存在记忆**：`/memories/[id]` 展示友好 404 页与返回首页链接。

---

## 7. Chrome Manifest V3 端侧捕获插件（`extension/`，High Risk）

> **目录清洁要求**：`extension/` 内**严禁存在 `node_modules/`**，Chrome `chrome://extensions` 可直接「加载已解压的扩展程序」指向 `extension/`。目录建议：`manifest.json`、`icons/`、`src/background.js`、`src/extractor.js`、`src/api.js`、`src/popup.html`、`src/popup.css`、`src/popup.js`。插件自动化单测由 `web/` 的 Vitest 统一执行。

1. **最小权限（`extension/manifest.json`）**：
   - `manifest_version: 3`
   - `permissions`: **仅允许** `["activeTab", "scripting", "storage"]`
   - `host_permissions`: **仅允许本机回环后端** `["http://127.0.0.1:8000/*", "http://localhost:8000/*"]`（**严禁** `<all_urls>`、`http://*/*`、`https://*/*`、`tabs`、`cookies`、`history`、`webRequest`）
   - `background`: `{ "service_worker": "src/background.js", "type": "module" }`
   - `action.default_popup`: `"src/popup.html"`；`commands._execute_action` 快捷键 `Alt+S`；提供简洁 PNG 图标。
2. **Service Worker 防断流（`extension/src/background.js`）**：
   - 监听 `chrome.runtime.onMessage` 的 `SAVE_CAPTURE` 消息，校验目标 `apiBaseUrl` 仅允许用户存于 `chrome.storage.local` 的合法 `http://` / `https://` 地址（**绝不接受网页内容注入或指定目标地址**），调用 `POST <apiBaseUrl>/api/v1/captures` 并将结果返回 Popup；即使用户点完保存立刻关掉 Popup，捕获请求也能可靠完成。
3. **端侧 DOM / 选区优先抽取（`extension/src/extractor.js`，带 `// @ts-check`）**：
   - **URL 安全校验**：仅允许 `http:` / `https:`；对 `chrome://`、`chrome-extension://`、`about:`、`file://`、`javascript:` 直接返回不支持提示，不注入脚本。
   - **抽取优先级**：
     1. 优先读取 `window.getSelection().toString().trim()`（`metadata.capture_mode = "selection"`）；
     2. 否则在**克隆节点**（绝不修改宿主页面实时 DOM）按优先级提取主正文容器：`#js_content`（公众号）、`.Post-RichText` / `.RichContent-inner`（知乎）、`#detail-desc` / `.note-content`（小红书）、`article`、`main`、`[role="main"]`，兜底 `document.body`；
     3. 移除非正文与潜在敏感表单噪音节点（`script`, `style`, `noscript`, `svg`, `nav`, `footer`, `aside`, `iframe`, `input`, `textarea`, `select`, `form`, `[aria-hidden="true"]`），规范化空行并截断至 `500_000` 字符以内（记录 `metadata.truncated`）；
     4. 仅返回 `{ source_type: "chrome_ext", source_url, raw_title, raw_content, metadata: { domain, capture_mode, truncated } }`，**严禁采集 Cookie、localStorage、密码或 Token**。
4. **极简 Popup 交互（`extension/src/popup.*`）**：
   - 打开即自动对当前活动标签页执行端侧抽取，展示标题、域名、模式徽章（`选区` / `正文`）与字符数；
   - 可选输入框「我为什么存它？（可选）」（≤2000 字）+ 「一键保存」（支持 `Cmd/Ctrl + Enter`）；
   - 清晰展示 `202`（已入队 + 安全打开 Web 详情页链接）、`200`（`deduplicated: true` 已收藏过）与离线/报错提示；
   - 折叠设置区保存 `apiBaseUrl`（默认 `http://127.0.0.1:8000`）与 `webBaseUrl`（默认 `http://localhost:3000`）至 `chrome.storage.local`，并附一句克制隐私提示（说明本机后端存储及若配置云端模型时的发送边界）；
   - **安全铁律**：全部 DOM 更新使用 `textContent` / 安全元素构造，**严禁 `innerHTML`**；严禁硬编码 API Key 或打印正文/意图日志。

---

## 8. 推荐内部 TDD 实现顺序（单 Spec 分步推进）

1. **Step 1**：FastAPI 精确白名单 CORS + `backend/tests/test_cors.py`（先跑绿后端回归）。
2. **Step 2**：初始化 `web/`（Next.js App Router + TS + Tailwind + Design Tokens + TanStack Query + `lucide-react` + Vitest/RTL）与 Typed API Client + 契约单测。
3. **Step 3**：Chrome MV3 插件（`manifest.json` + `extractor.js` + `api.js` + `background.js` + `popup.*`）+ 多站点 HTML Fixture 抽取与 API 单测 + Web `QuickCaptureModal`。
4. **Step 4**：`/inbox`（筛选/分页/有界轮询/失败重试）与 `/memories/[id]`（详情 + 四类信息分栏 + 安全 Markdown + `RelatedMemoryList` + 5 反馈闭环）。
5. **Step 5**：`/search`（混合语义搜索 + 安全片段高亮 + 关联记忆）与 `/`（Today Resurface 独立异步加载 + 缓存复用 + 5 反馈矩阵 + Inbox 速览）。
6. **Step 6**：全量检验（后端双维度 pytest/ruff + 前端 typecheck/lint/test/build + `extension` `// @ts-check`）并撰写 `docs/handoffs/005-handoff.md`。

---

## 9. 分级验收标准（Acceptance Criteria）

### P0（一票否决：必须全部满足）
- [ ] **AC-P0-1（分支、权限与信任根纪律）**：全部提交位于独立分支 `spec/005-web-and-extension`；`git diff main...HEAD -- evals/ AGENTS.md REVIEW.md docs/PRD.md docs/ARCHITECTURE.md docs/PROGRESS.md` 为空；后端仅改动 `config.py`、`main.py` 与新增 `tests/test_cors.py`；未改动 `.env` 与 `reusable_ai_product_workflow.md`。
- [ ] **AC-P0-2（后端精确 CORS 白名单与零回归）**：默认仅放行 `localhost:3000` / `127.0.0.1:3000`，拒绝外部源、任意未授权 `chrome-extension://` 及 `*`，`allow_credentials=False`；`backend/` 下 `ruff check`、`ruff format --check` 与 `EMBEDDING_DIM=1536` / `EMBEDDING_DIM=8` 全量 `pytest`（151 原测试 + 新增 CORS 测试）全绿。
- [ ] **AC-P0-3（严格契约与 5 种反馈状态一致）**：单测验证非 `snooze` 动作绝不传 `snooze_days: null` / `snooze_until: null`，`snooze` 天数 `1..365` / 时间范围合法；组件测试覆盖 5 反馈动作（特别验证 `not_useful` 不假删卡片、`snooze`/`done`/`archive` 同步状态、提交中防双击、失败不保留假成功状态）。
- [ ] **AC-P0-4（四类信息隔离与零幻觉展示）**：`user_intent`、`ai_summary`、`ai_inferred_use_case`、`reason_text` 视觉严格分离；空 `user_intent` 不由 AI 冒充；空 `evidence_memories` 不伪造证据；Today 与 Inbox 独立异步加载，Recall 慢/失败不阻塞页面，默认复用同日缓存不自动 `refresh=true`。
- [ ] **AC-P0-5（Chrome MV3 最小权限、Service Worker 与 XSS 防护）**：`extension/manifest.json` 仅申请 `["activeTab", "scripting", "storage"]` 与回环 `host_permissions`（无 `<all_urls>` / 敏感权限）；`background.js` 承担请求提交防 Popup 关闭断流；`extension/` 无 `node_modules`；全项目无 `dangerouslySetInnerHTML`、Popup 无 `innerHTML`、全部外链经 `isSafeHttpUrl` 校验、无硬编码密钥。
- [ ] **AC-P0-6（全量构建与自动化测试绿灯）**：`web/` 下 `npm run typecheck`（含插件 `// @ts-check`）、`npm run lint`、`npm run test`（Web API/组件 + Extension 抽取/API 单测）与 `npm run build` 全部退出码 `0`。

### P1（重要体验与质量要求）
- [ ] **AC-P1-1（轻量设计系统与差异化密度）**：统一复用 `globals.css` Design Tokens，5 个视图按任务采用差异化信息密度，桌面端与常见宽度无布局溢出、长标题/长 URL/中英文混排正常。
- [ ] **AC-P1-2（完整冷启动、有界轮询与基础可访问性）**：覆盖 §6.4 全部 12 种空态/异常态；`pending`/`processing` 有界轮询并在终止状态停止；关键按钮与表单具备清晰 label、`focus-visible` 焦点环及弹窗 Esc 关闭。
- [ ] **AC-P1-3（多站点 Fixture 抽取单测）**：使用模拟 GitHub、博客、知乎、公众号 `#js_content`、选区优先、空正文、超长截断与 `chrome://` 受限 URL 的 Fixture 验证抽取器健壮性。

### P2（可记录延后项，不作为本轮 Blocker）
- Playwright Chromium 扩展全自动 E2E 套件（规划为按需后续 `Spec 006`）。
- 真实多站点大样本（≥95%）自动化抽取基准库、深色模式切换与浏览器侧边栏实时推荐（规划为 V1.5）。

---

## 10. 验收命令与人工真实浏览器 E2E 清单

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

### 10.2 真实浏览器端到端联调验收清单（Agent A 验收阶段与人类共同执行）
启动顺序：`docker compose up -d`（确认 DB 向量维度与 `.env` 的 `EMBEDDING_DIM` 一致）→ `uvicorn app.main:app --host 127.0.0.1 --port 8000` → `python -m app.workers.ingestion_worker` → `npm --prefix web run dev` → Chrome `chrome://extensions` 加载 `extension/`：
1. **E2E-01（端侧捕获 + 意图保真）**：在 5+ 个真实网页（GitHub / 技术博客 / 知乎 / 已打开公众号 / 选区模式 / `chrome://` 受限页）使用插件保存并填写 `user_intent`；确认受限页友好拦截、有效页 `POST /api/v1/captures` 响应 < 300ms、快速关闭 Popup 不丢请求、Inbox 立即出现且 `user_intent` 逐字一致。
2. **E2E-02（异步理解 + 混合搜索）**：观察条目从 `pending/processing` 自动变为 `ready`，进入 `/search` 搜索自然语言查询，核验命中片段、`user_intent`、AI 摘要与关联记忆跳转。
3. **E2E-03（每日主动重现与证据回溯）**：确认 `/` 顶部 Today 与下方 Inbox 独立加载（Recall 期间 Inbox 可正常使用）；验证推荐理由、真实证据链接回溯与无幻觉展示。
4. **E2E-04（5 反馈闭环持久化）**：依次执行 `open` / `snooze` / `done` / `not_useful` / `archive`，核对页面即时状态与刷新浏览器后的持久化一致性（特别核验 `not_useful` 不假删）。
5. **E2E-05（异常与恢复）**：停止后端验证离线提示与恢复重试；验证重复收藏 `200 deduplicated` 提示与失败任务重试入口。

### 10.3 Handoff 交付单
在 `spec/005-web-and-extension` 分支写入 `docs/handoffs/005-handoff.md`（按 `docs/DEV_FRAMEWORK.md` 模板，含 commit 范围、改动文件清单、AC-P0 / AC-P1 逐项自查、全部自动化命令实测结果、本地联调步骤与任何偏离/风险说明）。
