# Spec 005: Next.js Web 主应用 + Chrome Manifest V3 端侧捕获插件（V1 MVP 收官）

- **所属里程碑**: M5（V1 MVP 端到端闭环收官）
- **Git 分支（铁律）**: 必须从最新 `main` 切出独立分支 **`spec/005-web-and-extension`** 开发与提交，**严禁直接 commit 到 `main`**
- **风险等级**: **High**（触及 FastAPI CORS 跨域安全边界与 `extension/manifest.json` 浏览器权限边界 → 验收走 `Deep` 3 视角并行审查 + 核实去噪；`web/src/**` 与 `extension/src/**` 同步覆盖功能/安全/契约审查）
- **状态**: Ready for Dev
- **前置必读**: [AGENTS.md](../../AGENTS.md)、[REVIEW.md](../../REVIEW.md)、[docs/DEV_FRAMEWORK.md](../DEV_FRAMEWORK.md)、[docs/PRD.md](../PRD.md)、[docs/ARCHITECTURE.md](../ARCHITECTURE.md)、[docs/PROGRESS.md](../PROGRESS.md)

---

## 1. 目标与用户价值
完成 AI Memory Layer V1 MVP 最后一公里，让用户通过浏览器与 Web 主应用直观体验完整主闭环：
1. **后端最小安全适配**：为 FastAPI 增加配置驱动的最小白名单 CORS 中间件，允许本地 Next.js Web（`localhost:3000` / `127.0.0.1:3000`）与 Chrome 插件安全调用 10 个既有 `/api/v1/*` 接口，拒绝任意外部源与通配符滥用。
2. **Next.js Web 主应用（`web/`）**：以「极简沉静阅读风」呈现核心体验——首页 **Today — 3 Memories Worth Revisiting**（可解释推荐理由 + 真实证据记忆 + 5 种反馈闭环）、**Knowledge Inbox**（待消化流 + 快捷录入 + 失败重试）、**Hybrid Search（Ask Your Memory）** 与 **Memory Detail & Memory Graph**。
3. **轻量 Chrome 端侧捕获插件（`extension/`，Manifest V3）**：坚持端侧 DOM / 选区优先抽取，严格遵守最小权限原则（仅 `activeTab` + `scripting` + `storage`，绝不申请 `<all_urls>`），支持一键保存 + 可选“我为什么存它（`user_intent`）”输入框。

---

## 2. 范围边界

### In Scope（本次必须完成）

#### 2.1 后端最小适配：CORS 最小白名单（`backend/app/core/config.py`、`backend/app/main.py`、`.env.example`）
1. **配置项（`backend/app/core/config.py`）**：
   - 新增 `cors_allow_origins: list[str]`，默认 `["http://localhost:3000", "http://127.0.0.1:3000"]`；
     - 支持在 `.env` 中使用 JSON 数组或逗号分隔字符串配置，自动去空白并过滤空项；
     - **强安全校验**：拒绝包含 `"*"` 或非法 scheme（仅允许 `http://` / `https://` / `chrome-extension://`），违规时 Pydantic 校验失败。
   - 新增 `cors_allow_origin_regex: str | None = r"^chrome-extension://[a-p]{32}$"`（仅匹配标准 32 位 Chrome 扩展 ID，可通过环境变量置空关闭或收窄为单个 ID；若配置为包含通配所有域名的宽泛正则需谨慎，默认严格限定 `chrome-extension://`）。
2. **中间件挂载（`backend/app/main.py`）**：
   - 使用 FastAPI `CORSMiddleware`：
     - `allow_origins=settings.cors_allow_origins`
     - `allow_origin_regex=settings.cors_allow_origin_regex or None`
     - `allow_credentials=False`（V1 无 Cookie 鉴权，严禁开启 `allow_credentials=True` 与正则/宽泛来源组合）
     - `allow_methods=["GET", "POST", "OPTIONS"]`
     - `allow_headers=["Content-Type", "Accept"]`
3. **环境变量模板与 Git 忽略**：
   - 在 `.env.example` 补充 `CORS_ALLOW_ORIGINS` / `CORS_ALLOW_ORIGIN_REGEX` 注释示例（**严禁修改本地 `.env`**）。
   - 在 `.gitignore` 补充前端/Node 构建产物忽略项：`node_modules/`、`web/.next/`、`web/out/`、`web/coverage/`、`*.tsbuildinfo`、`web/.env.local`（不移除既有安全规则）。
4. **单测（`backend/tests/test_cors.py`）**：
   - 验证 `http://localhost:3000`、`http://127.0.0.1:3000`、`chrome-extension://aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa` 预检与实际请求放行，且不返回 `Access-Control-Allow-Credentials: true`；
   - 验证 `https://evil.example.com`、`http://localhost:3001`（未配置端口）、`chrome-extension://invalid-id` 被拒绝（响应不含 `Access-Control-Allow-Origin`）；
   - 验证 `Settings(cors_allow_origins=["*"])` 被拒绝，以及逗号分隔字符串解析正确。

#### 2.2 Next.js Web 主应用（`web/`，App Router + TypeScript + Tailwind CSS）
- **技术与视觉基线（已拍板）**：
  - Next.js（App Router）+ TypeScript（`strict: true`）+ Tailwind CSS + 轻量自建语义组件（不引入重型 UI 组件库或富文本编辑器）。
  - **视觉风格**：**极简沉静阅读风**——浅色暖纸底（如 `#FAF8F5`）、洁净卡片底（`#FFFFFF` + 暖灰边框）、深墨正文、克制强调色；**`user_intent`（我的保存意图）与 AI 产物（`ai_summary` / `ai_key_points` / `ai_inferred_use_case`）在视觉卡片与标签上必须清晰区分、绝不混写**。
  - **测试栈**：Vitest + React Testing Library（`@testing-library/react`, `@testing-library/user-event`, `jsdom`）。
- **核心类型与 API 客户端（`web/src/lib/types.ts`、`web/src/lib/api.ts`、`web/src/lib/url.ts`）**：
  - 后端地址读取 `process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000"`（去除尾部斜杠）。
  - **强契约护栏（必须有单测覆盖）**：
    1. **`POST /api/v1/memories/{id}/feedback`（`FeedbackRequest` 严格约束）**：
       - 非 `snooze` 动作（`open` / `done` / `not_useful` / `archive`）序列化 JSON 时**必须彻底省略** `snooze_days` 与 `snooze_until` 字段（**严禁传 `null`**，否则触发后端 `422`）；
       - `snooze` 动作仅允许三选一：省略两字段（走后端默认 3 天）、传整数 `snooze_days`（严格 `1 <= days <= 365`）、或传带时区的 ISO-8601 `snooze_until`（严格落在 `(now, now + 365 days]` 内）；禁止同时传两者；
       - 未关联 `recall_event_id` 时省略该字段。
    2. **`POST /api/v1/search`（`SearchRequest` 严格约束）**：`extra="forbid"`，`limit` 为 `1..50` 整数；未选筛选条件时省略 `consumption_status` / `tags`。
    3. **`POST /api/v1/captures`（`CaptureInput` 严格约束）**：前端先校验 `raw_content` 非空（≤ 500,000 字符）、`source_url` 若填写必须为带主机名的 `http://` 或 `https://`；空白可选字段省略。
    4. **外链与渲染 XSS 防护（`web/src/lib/url.ts`）**：所有用户收藏的 `canonical_url` 在渲染 `<a href>` 前必须经 `isSafeHttpUrl()` 校验仅允许 `http:` / `https:`，并附带 `target="_blank" rel="noopener noreferrer"`；全文阅读与搜索片段高亮**严禁使用 `dangerouslySetInnerHTML`**。
- **页面与核心交互流**：
  1. **全局导航与状态栏（`web/src/app/layout.tsx` + `AppShell`）**：
     - 顶部导航：`Today`（`/`）、`Inbox`（`/inbox`）、`Search`（`/search`），右侧固定 **`+ 快速录入`** 按钮（打开 Quick Capture 抽屉/弹窗）与轻量的后端健康状态指示（调用 `GET /api/v1/health`）。
  2. **首页 Today — Proactive Recall Home（`/`，`web/src/app/page.tsx`）**：
     - **上半区：Today — 3 Memories Worth Revisiting**（调用 `GET /api/v1/recall/daily?limit=3`）：
       - 顶部展示生成时间、状态标签（`今日缓存` / `刚生成`）与 **`换一批 / 刷新重现`** 按钮（调用 `?limit=3&refresh=true`）；
       - 每张 `RecallCardView` 卡片展示：排序号 `#1..#3`、标题（跳转 `/memories/[id]`）、安全外链按钮、收藏日期、标签、消费状态；
       - **可解释推荐理由区块**：突出展示 `reason_text`，并在其下仅基于真实返回的 `evidence_memories` 渲染可点击证据标签（跳转 `/memories/[evidence.memory_id]`；为空时不展示、绝不编造）；
       - **保存意图区块**：若存在 `user_intent`，以暖色标识块原样展示“我当初为什么存它”，与 `ai_summary` 明确区分；
       - **5 种反馈按钮闭环**（携带 `recall_event_id`）：
         - `打开学习`（`open`）：提交正向信号并进入 `/memories/[id]`；
         - `推迟`（`snooze`）：提供快捷选项（3 天 / 7 天 / 14 天 / 自定义天数 `1..365`），提交后将该卡片从今日列表移除；
         - `已消化`（`done`）：提交后移出今日列表；
         - `这次没用`（`not_useful`）：提交负反馈并展示轻量确认提示；
         - `归档`（`archive`）：提交后移出今日列表；
       - 空态（0 条重现）：优雅提示当前暂无待重现记忆（例如刚收藏尚在 Inbox 或已全部处理），提供前往 Quick Capture / Inbox 入口。
     - **下半区：Knowledge Inbox 速览**（调用 `GET /api/v1/memories?consumption_status=inbox&limit=10`）：展示最新待消化条目、状态徽章、`user_intent` / `ai_summary`、快捷操作及「查看全部 Inbox →」入口。
  3. **Knowledge Inbox（`/inbox`，`web/src/app/inbox/page.tsx`）**：
     - 支持按 `consumption_status` 切换标签：`待消化 (inbox)` / `已推迟 (snoozed)` / `已消化 (done)` / `已归档 (archived)` / `全部`；
     - 支持按 `processing_status` 辅助筛选：`全部` / `处理中`（`pending`/`processing`）/ `已就绪 (ready)` / `失败 (failed)`；
     - 支持分页（基于 `GET /api/v1/memories` 的 `limit`/`offset`，注意接口直接返回数组 `MemoryView[]`，可通过 `limit + 1` 探测下一页）；
     - 展示每条记忆的处理状态、`user_intent`、`ai_summary`、标签与快捷反馈按钮；对 `processing_status === 'failed'` 条目提供 **`重试处理`** 按钮（调用 `POST /api/v1/memories/{id}/retry` 并刷新状态）。
  4. **快速录入弹窗 / 抽屉（`web/src/components/QuickCaptureModal.tsx`）**：
     - 支持 PRD V1 全部 3 种 Web 录入方式：
       - **纯文本 / 闪记**（`source_type: "web_note"`）：可选标题 + 必填正文 + 可选 `user_intent`；
       - **网页链接 + 摘录**（`source_type: "web_url"`）：必填 `http(s)://` URL + 可选标题 + 必填正文/摘录 + 可选 `user_intent`（界面简短提示“V1 不做服务端硬爬，一键抓网页请使用 Chrome 插件”）；
       - **导入 Markdown / 文本文件**（`source_type: "file_import"`）：端侧 `FileReader` 读取 `.md`/`.markdown`/`.txt`（校验非空与 ≤ 500,000 字符），自动填充标题与正文预览 + 可选 `user_intent`。
     - 提交 `POST /api/v1/captures`：正确区分 `202 Accepted`（新录入已入队）与 `200 OK`（`deduplicated: true` 重复提示），提供直达 `/memories/[memory_id]` 链接，并通知页面刷新列表。
  5. **混合语义检索 — Ask Your Memory（`/search`，`web/src/app/search/page.tsx`）**：
     - 搜索框支持自然语言模糊查询与关键词精确查询（支持回车提交 + 可选 `consumption_status` 与 `tags` 筛选）；
     - 调用 `POST /api/v1/search`，展示命中总数与结果列表；
     - 每条 `SearchHit` 展示：标题（跳转详情）、收藏时间、`consumption_status`、安全外链、`match_sources` 标签（语义 `dense` / 关键词 `sparse`）与融合分数、**`user_intent`**、**`ai_summary`**、**`matched_snippet`**（纯文本安全展示/拆分高亮，禁止 `dangerouslySetInnerHTML`）、标签与可点击的 **`related_memories`** 关联记忆；
     - 优雅处理 0 命中空态与后端 `503 Embedding unavailable` 错误提示。
  6. **记忆详情与关联图谱（`/memories/[id]`，`web/src/app/memories/[id]/page.tsx`）**：
     - 调用 `GET /api/v1/memories/{id}`（含 `404` 友好空页）；
     - 展示标题、安全原文外链、收藏/交互时间、`consumption_status`、`processing_status`、`next_review_at`、标签；
     - 若 `processing_status` 为 `pending`/`processing`，展示处理中状态与手动刷新按钮；若为 `failed`，展示 `ingestion_job.last_error` 与 **`重试处理`** 按钮（`POST /api/v1/memories/{id}/retry`）；
     - **意图与 AI 理解分栏**：独立暖色区块原样展示 `user_intent`；AI 卡片展示 `ai_summary`、`ai_key_points`（要点列表）与 `ai_inferred_use_case`；
     - **5 种反馈动作栏**：点击后按 `FeedbackResponse` 实时更新当前页状态与 `next_review_at`；
     - **轻量正文阅读区**：安全渲染 `cleaned_markdown`（可用无 `rehype-raw` 的轻量 Markdown 渲染器或安全纯文本结构化渲染，严禁 `dangerouslySetInnerHTML`，严禁引入重型富文本编辑器）；
     - **Memory Graph（双向关联记忆区）**：展示 `related_memories`（区分方向/关系类型 `related_topic` / `same_project` / `follow_up` / `contradicts`、关联强度 `strength` 与简短关联理由 `reason`），支持一键跳转到关联记忆详情页。

#### 2.3 轻量 Chrome 端侧捕获插件（`extension/`，Manifest V3）
> **打包清洁要求**：**不要在 `extension/` 下生成 `node_modules/`**，确保 Chrome `chrome://extensions` 可直接「加载已解压的扩展程序」指向 `extension/` 目录且目录轻量整洁；插件的 Vitest 自动化测试由 `web/` 的测试配置统一运行（或独立脚本指向 `extension/tests/`）。

1. **Manifest V3 最小权限（`extension/manifest.json`）**：
   - `manifest_version: 3`
   - `permissions`: **仅允许** `["activeTab", "scripting", "storage"]`；
   - **严禁申请** `<all_urls>`、`http://*/*`、`https://*/*`、`tabs`、`cookies`、`history`、`webRequest`、`storage` 之外的无关权限；依赖 FastAPI 对 `chrome-extension://[a-p]{32}` 的最小 CORS 白名单完成本地后端通信（不声明宽泛 `host_permissions`）；
   - 配置 `action.default_popup: "src/popup.html"` 与 `_execute_action` 快捷键 `Alt+S`（对齐 PRD Flow 1），并附带简洁 PNG 图标（`extension/icons/`）。
2. **端侧 DOM / 选区抽取模块（`extension/src/extractor.js`）**：
   - **URL 安全校验**：仅允许 `http:` / `https:`；对 `chrome://`、`chrome-extension://`、`about:`、`file://`、`javascript:` 等内部协议直接返回友好拒绝状态，不执行脚本注入；
   - **选区优先 + 主正文降噪抽取**：
     1. 优先读取 `window.getSelection().toString().trim()`，若非空则作为 `raw_content`（`metadata.capture_mode = "selection"`）；
     2. 否则在克隆节点（**绝不修改宿主页面实时 DOM**）上按优先级探测主正文容器：`#js_content`（微信公众号）、`.Post-RichText` / `.RichContent-inner`（知乎）、`#detail-desc` / `.note-content`（小红书）、`article`、`main`、`[role="main"]`，兜底 `document.body`；
     3. 移除非正文噪音节点（`script`, `style`, `noscript`, `svg`, `nav`, `footer`, `aside`, `iframe`, `[aria-hidden="true"]`），规范化空行并截断至 `500_000` 字符以内（记录 `metadata.truncated`）；
   - 返回 `{ source_type: "chrome_ext", source_url, raw_title, raw_content, metadata: { domain, capture_mode, truncated } }`；**严禁采集 Cookie、localStorage、表单密码或隐私 Token**。
3. **Popup 交互与 API 通信（`extension/src/popup.html`、`popup.css`、`popup.js`、`api.js`）**：
   - 打开弹窗自动通过 `chrome.scripting.executeScript` 在当前活动标签页运行端侧抽取，展示页面标题、域名、抽取模式徽章（`选区` / `正文`）与字符数预览；
   - 提供可选输入框 **"我为什么存它？（可选）"**（`user_intent`，≤ 2000 字）与 **一键保存** 按钮（支持 `Cmd/Ctrl + Enter` 提交）；
   - 通过 `extension/src/api.js` 调用 `POST <apiBaseUrl>/api/v1/captures`：
     - `202`：提示「已保存，正在后台理解与建图」，附安全链接跳转到 `<webBaseUrl>/memories/<memory_id>`；
     - `200`（`deduplicated: true`）：提示「该内容已收藏过」，附链接跳转到已有记忆；
     - 网络不可达或 `4xx`/`5xx`：清晰提示排查本地后端服务（不泄露敏感信息）；
   - 折叠式设置区（持久化至 `chrome.storage.local`）：可配置 `apiBaseUrl`（默认 `http://127.0.0.1:8000`）与 `webBaseUrl`（默认 `http://localhost:3000`），保存前严格校验 `http://` 或 `https://`；
   - **XSS 防护**：Popup DOM 渲染一律使用 `textContent` / 安全节点构造，**严禁对页面标题、URL 或后端返回使用 `innerHTML`**；严禁硬编码任何 API Key 或打印敏感内容日志。

---

### Out of Scope（严禁顺手做）
- **严禁修改受保护文件与可信根**：`AGENTS.md`、`REVIEW.md`、`docs/PRD.md`、`docs/ARCHITECTURE.md`、`docs/PROGRESS.md`、`evals/**`、根目录 `.env`、根目录未追踪的 `reusable_ai_product_workflow.md`。
- **严禁直接 commit 到 `main` 分支**（全部提交必须在 `spec/005-web-and-extension` 分支）。
- **严禁触碰后端核心业务与数据库 Schema**：不修改 Alembic 迁移、`backend/app/models/**`、`backend/app/services/**`、`backend/app/workers/**`、`backend/app/evals/**`、`backend/app/api/v1/routes.py`（后端仅允许改 `config.py`、`main.py` 及新增 `tests/test_cors.py`）。
- **严守 PRD Anti-Goals**：不做团队协作/多用户登录鉴权、不做重型富文本协同编辑器、不做商业化计费、不做纯服务端爬虫抓国内平台、不做 V1.5 Chrome 侧边栏实时推送或 MCP Server。

---

## 3. 验收标准（Acceptance Criteria）
- [ ] **AC1（分支、权限与信任根纪律）**：全部提交位于从最新 `main` 切出的独立分支 `spec/005-web-and-extension`；`git diff main...HEAD -- evals/ AGENTS.md REVIEW.md docs/PRD.md docs/ARCHITECTURE.md docs/PROGRESS.md` 为空；后端仅修改 `config.py`、`main.py` 与新增 `tests/test_cors.py`；未改动 `.env` 与 `reusable_ai_product_workflow.md`。
- [ ] **AC2（后端 CORS 最小白名单与零回归）**：
  - `backend/tests/test_cors.py` 全部通过（白名单放行、Chrome 扩展正则放行、外部非法源拒绝、`*` 拒绝、`allow_credentials=False`）；
  - 后端全量测试在 `EMBEDDING_DIM=1536` 与 `EMBEDDING_DIM=8` 下均全绿（原有 151 项 + 新增 CORS 测试），`ruff check` 与 `ruff format --check` 全绿。
- [ ] **AC3（Web 核心页面与严格 API 契约）**：
  - 完整实现 `/`（Today Resurface + Inbox 速览）、`/inbox`（筛选/分页/重试）、`/search`（混合检索 + `user_intent` + `matched_snippet` + `related_memories`）、`/memories/[id]`（详情 + 意图/AI 分离 + 安全 Markdown + 双向关联跳转 + 5 反馈闭环）与全局 Quick Capture 抽屉（`web_note` / `web_url` / `file_import`）；
  - 单测严格验证 `FeedbackRequest` 在非 `snooze` 动作下不序列化 `snooze_days`/`snooze_until`（绝不传 `null`），`snooze` 天数 `1..365` 与 `snooze_until` `(now, now+365d]` 校验正确；
  - 外链全部经过 `http/https` 安全校验，全项目无 `dangerouslySetInnerHTML`，无硬编码 API Key。
- [ ] **AC4（Chrome Manifest V3 插件最小权限与端侧抽取）**：
  - `extension/manifest.json` 仅申请 `["activeTab", "scripting", "storage"]`，无 `<all_urls>` / 宽泛 `host_permissions` / 敏感权限；`extension/` 目录无 `node_modules` 污染，可直接 Load Unpacked；
  - 自动化单测覆盖选区优先抽取、主流容器抽取（含 `#js_content` / `article` / `main`）、噪音节点移除（不污染原 DOM）、超长截断、`chrome://` 与 `javascript:` URL 拦截、以及 Popup API 请求体与错误处理；
  - Popup 渲染无 `innerHTML` 注入风险，无硬编码密钥。
- [ ] **AC5（构建与全量自动化检验）**：
  - `web/` 下 `npm run typecheck`、`npm run lint`、`npm run test`（涵盖 Web + Extension 单测与组件集成测试）与 `npm run build` 全部通过且退出码为 `0`；
  - 提供清晰简洁的本地联调运行说明（例如在 `docs/handoffs/005-handoff.md` 中给出启动 Postgres + FastAPI + Worker + Next.js + Chrome 加载插件的准确步骤）。
- [ ] **AC6（Handoff 交付单）**：在 `spec/005-web-and-extension` 分支写入 `docs/handoffs/005-handoff.md`（包含 commit 范围、改动文件清单、AC1–AC6 逐项自查、后端两组维度测试结果、Web/Extension 测试数与 `next build` 结果、以及任何风险或偏离说明）。
