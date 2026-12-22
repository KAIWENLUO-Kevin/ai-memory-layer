# Handoff 005 · Web 主应用与 Chrome MV3 端侧捕获（Round 1/3）

- 对应 [Spec 005 Rev 2.1](../specs/005-web-and-extension.md)，风险 High，交 Agent A 进行 Deep 审查和分层验收。
- 本地分支 `spec/005-web-and-extension`，开发范围 `73d4c7b..3ae03ad`，含本交付单的完整范围用 `git diff main...spec/005-web-and-extension` 查看。未推送、合并或打 Tag。
- 进入任务时 `main` 已领先本地 `origin/main` 四个提交。工作区已有 `docs/PRD.md` 未提交修改和 `reusable_ai_product_workflow.md` 未跟踪文件，两者均原样保留。未改根 `.env`。
- 结论为 Builder 已完成实现及自动化自查，Layer A 和 Layer B 尚待 Agent A 与人类确认。

## 提交与改动文件

| 提交 | 文件及职责 |
| --- | --- |
| `b5026c3` | `.env.example`、`backend/app/core/config.py`、`backend/app/main.py`、`backend/tests/test_cors.py` 提供来源解析、精确 CORS 策略和正反例测试 |
| `1c23075` | `.gitignore`、`web/{package.json,package-lock.json,tsconfig.json,eslint.config.mjs,postcss.config.mjs,vitest.config.ts}`、`web/src/app/globals.css`、`web/src/lib/{types,api,url}.ts`、`web/tests/{setup.ts,ui.tsx,api.test.ts}` 提供工程配置、设计变量、类型与请求契约 |
| `0d57201` | `extension/manifest.json`、`extension/icons/{16,48,128}.png`、`extension/src/{background,api,extractor,popup}.js`、`extension/src/popup.{html,css}` 提供端侧抽取、清洗和提交。`web/src/app/layout.tsx`、`web/src/components/{Shell,QuickCaptureModal}.tsx`、`web/tests/{api.test.ts,capture.test.tsx,extension.test.ts}` 覆盖全局录入、插件和超时。`.gitignore` 仅追加 Next 开发时生成的局部文件 |
| `0f7f2e3` | `web/src/app/{inbox,memories/[id]}/page.tsx`、`web/src/components/{Memory,FeedbackBar,Detail}.tsx`、`web/src/lib/{lists,sync}.ts`、`web/tests/memory.test.tsx` 实现筛选分页、有界轮询、阅读和反馈一致性 |
| `70fe5c6` | `web/src/app/{page.tsx,search/page.tsx}`、`web/src/lib/api.ts`、`web/tests/views.test.tsx` 实现 UTC 每日重现、Inbox 速览、混合搜索、降级与跨视图回归 |
| `3ae03ad` | `backend/tests/seed_e2e.py` 核验目标、运行真实 Worker 管线与准备 13 条合成数据 |

## AC 自查

| AC | 实现与验证 | 剩余验收 |
| --- | --- | --- |
| P0-1 | 指定分支起点为 `73d4c7b`。`git diff main...HEAD -- evals/ AGENTS.md REVIEW.md docs/PRD.md docs/ARCHITECTURE.md docs/PROGRESS.md` 为空，后端仅 4 个允许文件。 | 交接单提交后复核完整 diff |
| P0-2 | 默认两条精确来源，JSON/CSV 和单个扩展来源可配，非法源拒绝，禁凭据。预检和普通请求分别断言。两组 172 项全绿。 | CORS 仅限制网页跨源读取。其他获主机权限的扩展仍可访问，必须只监听个人可信回环地址。 |
| P0-3 | 五种动作、带时区时间与整数范围、未用字段省略、同 ID 互斥、失败不重投。普通 inbox 与到期 snoozed 负反馈保留，done 的 open 和 not_useful 剔除。Search 按过滤条件原地更新和重计 total，晚返回响应再次同步。 | 人工跨页面复核，尤其是超过 30 天的 done。 |
| P0-4 | 意图、理由及返回的证据、摘要、AI 推测分开。慢请求和 503 不阻塞 Inbox。UTC 定时器和 visibilitychange 同步日期，自动请求不带 refresh。 | 跨日由假时钟验证。 |
| P0-5 | MV3 最小权限及本地 origin 二次校验、仅接受本扩展弹窗、固定路径、禁止重定向、敏感链接清洗、隐藏节点与选区过滤。无插件依赖目录，源码扫描无危险 HTML 写入。 | 真实 Chrome 安装、权限、快捷键和关闭弹窗后的交付需人工验证。 |
| P0-6 | 下表各命令退出码均为 0。确认 tsc 枚举全部四个插件 JS。 | 无自动化失败 |
| P0-7 | 覆盖四个路由、三种录入、去重、失败重试、详情与安全 Markdown、关联与五反馈。处理中按两条单状态流读取至所需前缀，以创建时间和 UUID 降序合并去重后分页，不对当前页二次筛选。 | 真实全链路见 Layer A |
| P1-1 | 统一暖纸底、深绿强调和意图引用，卡片、列表、搜索、阅读页、弹窗分级。Ego 浏览器实测收件箱视口 375、768、1024 px 均无横向溢出。 | 未穷举各路由的长文与分辨率组合 |
| P1-2 | 对照 §6.4 的 12 态实现首条引导、沉淀期、处理进度、不足三条、回顾完成、零命中、离线、503、失败、空筛选、缺字段和 404。3 秒一次上限 20 次，聚焦可在 5 秒内刷新，原生 dialog 和可见焦点环。 | 断网恢复及键盘可访问性需人工全面复核 |
| P1-3 | GitHub/博客通用 article、main 结构，知乎、公众号、小红书选择器和选区、受限协议、空内容、长标题及正文、隐藏和敏感输入、URL 清洗均有夹具。 | 合成 DOM 未证明真实站点抽取完整率 |

## 自动化结果

macOS arm64，Python 3.12.16、pytest 9.2.0、Ruff 0.17.8，Docker Compose 5.6.1。Node 22.24.0、npm/npx 10.9.9、Next 16.5.3。后端测试也在 `memory_e2e` 中执行，沿用现有 pytest 隔离 Schema。最后一轮结果如下。

| 目录 | 命令 | 结果摘要 |
| --- | --- | --- |
| backend | `ruff check . && ruff format --check .` | All checks passed! 49 files already formatted |
| backend | `EMBEDDING_DIM=1536 pytest -q` | 172 passed in 21.49s |
| backend | `EMBEDDING_DIM=8 pytest -q` | 172 passed in 20.67s |
| web | `npm run typecheck` | tsc --noEmit，0 诊断 |
| web | `npm run lint` | eslint src tests，0 诊断 |
| web | `npm run test` | Vitest 4.0.18，5 files passed、53 passed。api 6、extension 14、capture 8、memory 17、views 8 |
| web | `npm run build` | next build --webpack，Compiled successfully，静态生成 5/5。首页、Inbox、Search 为静态壳，详情为动态路由 |
| 独立临时副本 | `npm ci --offline --no-audit --no-fund && npm run typecheck && npm run test` | 仅源码、锁文件、配置与插件，复验 53/53，无预生成 .next 依赖 |

CORS 先见缺少工厂的红灯。前端先写契约与各阶段测试，安装期间 npm 多次连接重置，Vitest 4.1 组合触发 npm 依赖解析错误，固定 Vitest 4.0.18 和 Vite 7 后恢复。部分测试首次可执行时实现已经存在，未逐项观察到先红。实测红灯覆盖文件控件、普通 #code 锚点误删、无效文件、晚返回搜索与重复搜索恢复等问题，修复后回归均通过。npm 提示 ESLint 9 生命周期结束。未变更 AI 管道、算法、Prompt 或 Eval 可信根，本轮未另跑真实模型 Eval。

## 分阶段实测记录

1. 迁移前确认 `memory_e2e` 不存在，从 template0 新建空库，核对当前数据库和空 public 后运行未改动的 Alembic。确认 revision 003、七张业务表全部解析到独立库的 public、维度 1536、Fake providers。FastAPI 实际健康请求 200 且回传授权来源，未授权端口预检 400。
2. 场景 A 空库列表、每日召回均为空。真实 Web 请求层三种录入和插件 `save` 函数各提交一条，均 202。插件仅模拟 Chrome sender 和 storage，网络直连隔离 FastAPI。验证 URL 凭据清洗、意图空格保真。三种 Web 录入再次提交均 200，回读核实空意图可补写、已有意图保留。
3. 启动独立 Worker 后四条由 pending 变 ready，详情有正文与摘要，当天 Today 仍为零条。done 返回 201，详情持久化，Inbox 从 4 条变 3 条，非失败任务重试 409。
4. 场景 B 停 Worker 后运行夹具，真实调用 understand、embed、link，补时间与边界状态后重启。搜索 pgvector 成功，五个独立目标分别刷新、回溯证据标题与 ID、反馈 201、回读同日缓存和详情。open、not_useful 保留，snooze、done、archive 移出。失败项重试 202 后回读 ready。
5. Ego Lite 浏览器运行真实 Next dev 和上述后端。Today 点击证据进入详情并读取正文。按待消化搜索 pgvector 得 6 条，对一条点已消化后变 5 条，资源计数仅一笔 Search。弹窗实际提交闪记、网址摘录、Markdown 文件，三次均显示已入队，Esc 可关闭，Inbox 看到新条目。另一标签页直接提交模拟插件来源，切回刚载入的 Inbox，单次观察约 156 ms 看到新标题，0 次 Recall。这个数字仅用于复查聚焦，不是性能基线。
6. 浏览器内调用抽取函数检查合成 DOM，600 字标题裁至 512、500001 字正文裁至 500000 且标截断，隐藏选区回退，正常三字选区优先，敏感查询和 hash 移除。未在真实 Chrome 扩展上下文运行。后续弹窗焦点与无效文件、搜索缓存竞态、503 提示等调整经自动化复验，未重复整轮浏览器联调。
7. 联调服务已停止。复查数据库、表归属与版本后仅删除本轮独立库，查询 `pg_database` 返回 `memory_e2e remaining 0`。原运行中的 Compose db 保持运行。

## 复现与安全清理

使用完整 Node 22 工具链。本机没有全局 npm，已校验官方 SHA256 并在临时目录解压完整 Node，当前会话可先执行 `export PATH="/private/tmp/m5.ZtOkRl/bin:$PATH"`。临时目录会被系统回收，届时需使用已安装的完整 Node 22。以下命令从仓库根开始，各步异常必须停止，不允许改指向个人库或清理已有同名库。

### 1. 创建空库并准备环境

```bash
docker compose up -d db
docker compose exec -T db pg_isready -U memory
docker compose port db 5432
docker compose exec -T db psql -U memory -d postgres -Atc "SELECT current_database(), EXISTS(SELECT FROM pg_database WHERE datname='memory_e2e')"
```

必须核对映射 `127.0.0.1:55432` 和 `postgres|f`。只在确认不存在时新建。

```bash
docker compose exec -T db createdb -U memory -T template0 memory_e2e
```

在每个后端终端从仓库根执行同一环境块。关闭命令追踪，密码仅在进程环境内传递。仅连接已核实的本机 Compose 端口。

```bash
cd backend
source .venv/bin/activate
set +x
export USE_FAKE_PROVIDERS=true EMBEDDING_DIM=1536 PYTHONPATH=.
export DATABASE_URL="$(python -c 'from app.core.db import engine; u=engine.url; assert u.host=="127.0.0.1" and u.port==55432 and not u.query;print(u.set(database="memory_e2e").render_as_string(hide_password=False))')"
test -n "$DATABASE_URL" || exit 1
```

仅第一个终端在新建库执行迁移。迁移前检查没有业务表，迁移后 `check` 校验真实连接、版本、向量维度和所有业务表。若存在任何意外表或回退，停止并报告。

```bash
python -c 'from app.core.db import engine; c=engine.connect(); assert c.exec_driver_sql("select current_database()").scalar()=="memory_e2e" and not c.exec_driver_sql("select tablename from pg_tables where schemaname=$$public$$").all()' &&
alembic upgrade head &&
python tests/seed_e2e.py check
```

### 2. 场景 A

- 后端终端一运行 `python tests/seed_e2e.py check && uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log`。
- 后端终端二运行 `python tests/seed_e2e.py check && python -m app.workers.ingestion_worker`。检查阶段性 pending 可稍后启动此终端。
- Web 终端在仓库根运行 `npm --prefix web ci && npm --prefix web run dev`，打开 `http://127.0.0.1:3000`。先看零条引导，再测试录入与异步状态。
- Chrome 打开 `chrome://extensions`，在测试配置中启用开发者模式，加载已解压缩的 `extension/` 目录。确认权限和 Service Worker 无报错，可将阅读页切到 `http://127.0.0.1:3000`。用工具栏或 Alt+S 打开，控制台不得泄露正文和意图。对同正文分别测试原意图为空、非空，确认重复提示与详情。仅使用无敏感内容的测试页。

### 3. 场景 B

待队列排空，停止 Worker，暂停录入。保持上述后端环境并运行以下命令。重复造数会拒绝，应使用新建独立库重测。

```bash
python tests/seed_e2e.py check && python tests/seed_e2e.py seed &&
python tests/seed_e2e.py check && python -m app.workers.ingestion_worker
```

- 数据包括 5 条 10–18 天带意图历史、2 条 1–2 天关联锚点、到期与未来 snoozed、archived、冷却内与冷却外 done、1 条模拟失败。失败样本由跑完管线的条目设置失败状态，可能已有摘要，便于验证状态和人工重试。Fake 向量没有真实语义，图边可能为空，推荐证据来自实际响应。
- 首页点「换一批」绕过同日缓存。可在本地 `/docs` 调用 `GET /api/v1/recall/daily?limit=10&refresh=true` 查看更深排名的过期 done，再用该事件验证 open 或 not_useful 的同日剔除。冷却内、未到期、归档与失败条目应被排除。分别用不同条目验证五动作，切回 Search 和详情复核。必要时另建全新轮次，不改生产阈值。
- 只在此隔离环境停 FastAPI 验证离线态并重启，复核局部重试、Health 恢复、受限页、快速关窗后 Service Worker 是否继续提交。

### 4. 清理

停止测试客户端、Web、Worker 和 FastAPI。仅在本轮成功新建该库且无其他占用时，从保留上述环境的 backend 终端执行。验证失败不得删除。保留原 Compose 服务，不使用强制断连或删除卷。

```bash
python tests/seed_e2e.py check &&
docker compose exec -T db dropdb -U memory memory_e2e &&
docker compose exec -T db psql -U memory -d postgres -Atc "SELECT count(*) FROM pg_database WHERE datname='memory_e2e'"
```

预期最后返回 0。

## 限制与待验收项

- Chrome 扩展可直接加载的目录、清单、图标和入口已检查，`find extension -name node_modules` 为空。没有代替人类在 Chrome 安装插件，真实站点、快捷键冲突、弹窗交付给 Worker 后立即关闭、断网及恢复均待 Layer A。Worker 意外终止、网络异常或超时不保证送达。清洗覆盖已知凭据模式，无法识别正文内所有敏感信息。
- 后端 pending 时 cleaned_markdown 可为空，详情先展示可用的意图和安全外链，接口提供正文后再展示。ready 后 link 仍可能运行。处理中双流合并需要读取到当前页的前缀，深分页开销随页数上升，两个请求间并发状态变化不具备数据库快照一致性。
- 未测真实模型，未运行 Playwright 套件。Layer A 的 E2E-01 至 05 和 High / Deep 审查由 Agent A 与人类合并前完成。Layer B 尚未充分验证。请分开记录真实站点清单及抽取完整率口径、端侧 DOM 耗时、Capture API 样本数与 P95、点击至看到结果耗时、后台 understand + link 耗时，注明环境和模型。当前没有证据宣称达到 95％ 或 P95 <300 ms。

## Round 2/3 · 四项增量修复

- 分支 `spec/005-web-and-extension`，Round 1 基线 `97f3aa2`，修复与测试提交 `fa18673783c414781b2ef9504f50e0444131f03f`。实现和测试共 11 个文件，交付单单独提交。Agent A 可用 `git diff 97f3aa2..HEAD` 复审本轮内容。
- 先添加 9 项回归测试。在未改动实现的基线上执行 `npm run test`，退出码 1，8 项复现失败、54 项通过，其中常驻顶部入口对照组通过。修复后 62 项全部通过，保留原有 53 项测试和断言。

### 缺陷、复现与修复

| 问题 | 红灯复现 | 修复与边界覆盖 |
| --- | --- | --- |
| Major #1 首条录入弹窗消失 | 首页和收件箱分别从空态提交。列表渲染第一条记忆后，原 dialog 已不在文档中。 | Shell 持有唯一常驻弹窗与打开状态，两个空态按钮通过 Context 调用同一打开函数。新增 `first-capture.test.tsx` 三组真实 Shell 与页面组合，共用 Shell 的 QueryClient。先确认 0→1 的条目已渲染，再检查原弹窗仍打开、入队提示可见、详情链接使用响应的 memory_id，关闭后从顶部重开为空白表单。`capture.test.tsx` 也通过 Shell 测试顶部入口。 |
| Major #2 整秒排在同秒小数之前 | 两种处理状态合并时，整秒 UUID 尾号 f 的条目错误排在 .500000Z 之前。 | `lists.ts` 拆分整秒和小数，仅将小数补齐至 6 位，按时间与 UUID 依次做确定性降序比较。`memory.test.tsx` 验证整秒、1 和 2 微秒、.5 与 .500000、Z 与 +00:00、同刻 UUID 次序及连续四页的实际条目与下一页探测项。 |
| Major #3 只读内容丢失 | false 和 FALSE 根节点回退到其他正文，内部只读段落丢失，局部选区模式错误变成 article。 | `extractor.js` 在自包含的 extract 内仅排除非 false 的 contenteditable 节点。`extension.test.ts` 增加 4 项，核对只读根节点、内部段落、大小写、局部选区精确文本和 selection 模式。空值、true、plaintext-only、可编辑祖先内的只读后代、表单、密码与隐藏内容继续过滤。 |
| Minor #1 跨日点击无响应 | 旧日请求已成功，仅调整系统时间跨日，未触发定时器或 visibilitychange，点击后新日期 Query Key 仍不存在。 | `useDay` 暴露稳定 sync 回调，跨日点击同步日期并重新安排单一定时器，卸载清理监听与定时器。`views.test.tsx` 验证新键成功、只增加一次普通请求、无 refresh=true，推进至原定时器截止时间后无重复。原有前台跨日、同日手动强刷测试仍通过。 |

### 交付验证

以下命令最终退出码均为 0。首次类型检查指出新增排序夹具缺字段，已补齐 MemoryView 类型字段后重新运行全套 Web 验证。

| 目录 | 命令 | 结果 |
| --- | --- | --- |
| backend | `ruff check . && ruff format --check .` | All checks passed，49 files already formatted |
| backend | `EMBEDDING_DIM=1536 pytest -q` | 172 passed in 23.81s |
| backend | `EMBEDDING_DIM=8 pytest -q` | 172 passed in 24.04s |
| web | `npm run typecheck`、`npm run lint` | 均无诊断 |
| web | `npm run test` | 6 个文件，62/62，含 api 6、capture 8、first-capture 3、extension 18、memory 18、views 9 |
| web | `npm run build` | Next 16.5.3 编译与类型检查通过，静态页面 5/5，详情动态路由正常 |

- 数据库沿用 Round 1 独立库流程。先确认库名空闲并从 template0 新建，核验空库与实际连接后迁移，确认 revision 003、七张业务表归属、Fake providers 和 1536 维。两组 pytest 使用各自隔离 Schema。结束后再次核验并仅删除本轮新建的独立库，查询结果 `memory_e2e remaining 0`。
- 已检查 `git diff --check`、`--stat`、`--name-only` 的 `97f3aa2..HEAD` 增量以及暂存区和工作区。用户原有 PRD 修改与未跟踪文件未纳入提交。未改后端、迁移、受保护文档或 evals。
- 本轮使用 Vitest、RTL、模拟网络、DOM 及假时钟，未重新执行真实浏览器 E2E。待人工复核两个空态与顶部入口的原生弹窗关闭和重开、真实处理队列的跨页排序、Chrome 插件在只读文章中的精确选区和编辑区过滤，以及后台节流跨 UTC 午夜后的首次点击。Layer A/B 与最终验收仍由 Agent A 和人类负责。

## Round 3/3 · Layer A 终轮增量修复

- 分支 `spec/005-web-and-extension`，基线 `a7662c6`，实现与测试提交 `506eac1004385666b76d63d1fe7c0d1997aea2ce`。Agent A 可用 `git diff a7662c6..506eac1` 复审 7 个实现文件及 3 个测试文件。交付单另行提交。
- 按用户反馈，Layer A 的 E2E-01 至 05 核心链路和五反馈持久化此前已通过。以下是本轮 Builder 自动化复验记录。
- 先在原实现新增 19 项回归测试，首次执行 `npm run test` 退出码 1，15 项失败、66 项通过。通过的新增对照覆盖冷启动、普通网页标题和两种提交组合键。修复后全量 81/81 通过。

### 缺陷、改动与回归测试

| 编号 | 原始表现 | 修复和验证 |
| --- | --- | --- |
| Major #1 · B2.4 | 刷新后前端丢失本地完成标识，误显示沉淀期提示 | 已核对后端同日缓存契约。首页保留本地 completed，并在 cached 为 true 且 items 为空时恢复「今日回顾已完成」。views 测试覆盖两种空响应的标题与说明，冷启动仍显示「给新记忆一点时间」。 |
| Major #2 · C4 | 公众号标题显示为通用平台名 | 自包含 extract 复用可见性与文本过滤，优先读取非空 #activity-name。页面标题为空、「微信公众平台」或「微信公众号」时允许从 og:title 补充，最后回退页面标题。extension 测试覆盖可见标题、隐藏祖先、空标题、普通网页、去 NUL 和 512 个 Unicode 码点截断。 |
| Major #3 · C2、准备 4 | 快捷键打开后取页失败原因不清，缺少显式退出入口 | 先查当前窗口，再查最近聚焦窗口。缺失时等待 80ms 后仅重试一轮。受限协议、缺失访问权限或注入异常、空正文分别给出固定提示。关闭按钮和 Escape 在异步读取前绑定，捕获阶段处理意图框中的 ⌘/Ctrl + Enter，忽略长按重复事件及提交期间的按键。extension 测试加载实际 popup.html 和 popup.js，在独立 DOM 中模拟 Chrome 接口，检查目标标签、时序、错误脱敏、失败后关闭和单次提交。未增加权限。 |
| Minor #1 · A1.1 | 首次记忆检查期间闪现「待消化收件箱已清空」 | Preview 等待检查结束，检查失败提供局部重试。views 测试延迟返回全库检查，确认期间不提前显示任一空态，返回零条后显示首次录入按钮。 |
| Minor #2 · A3.1 | 搜索历史气泡遮挡筛选按钮 | 为查询输入框设置 autocomplete=off，views 测试检查最终渲染属性。 |
| Minor #3 · A1.4/A2.4 | AI 推测用途标签对比度偏弱 | Detail 使用已有深绿标签和细分隔线，保留小字号与中性背景。memory 测试核对标签样式及暖色意图引用独立性。 |

### 终轮门禁与待复核事项

| 目录 | 命令 | 结果 |
| --- | --- | --- |
| backend | `ruff check . && ruff format --check .` | 退出 0，All checks passed，49 files already formatted |
| web | `npm run typecheck`、`npm run lint` | 均退出 0，无诊断 |
| web | `npm run test` | 退出 0，6 文件 81 项通过。api 6、capture 8、first-capture 3、extension 32、memory 19、views 13 |
| web | `npm run build` | 退出 0，Next 16.5.3 编译、类型检查及静态生成 5/5 通过，详情动态路由正常 |

- 已检查 `extension/` 无 node_modules，受保护路径相对 main 的提交差异为空。后端相对本轮基线无改动，本轮按指定清单执行 Ruff，未运行 pytest 或操作数据库。
- 尚待真实浏览器复核公众号页面、⌥S 在不同窗口的 activeTab 授权和回退、关闭与提交快捷键。浏览器可能自行决定是否显示历史建议，还需核对刷新完成态、空库首屏与详情视觉层级。未重跑真实浏览器 E2E，交回 Agent A 终轮复审与人类验收。
