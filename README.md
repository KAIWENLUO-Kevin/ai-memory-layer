# 拾忆 · AI Memory Layer

拾忆是一个在本机运行的个人知识库。收藏网页时写下一句「我为什么存它」，以后可以按这句话搜索。即使忘了搜，拾忆也会根据你最近关注的内容，推荐值得重读的旧收藏。

比如，两周前你存了一篇 pgvector 索引调优笔记，备注是「查询变慢时，对照参数排查」。最近你又在研究混合检索。「今日重现」可以把这篇笔记推荐给你，附上当时的备注和最近收藏的相关文章。

[快速开始](#快速开始) · [设计取舍](#设计取舍) · [评测结果](#评测结果) · [已知限制](#已知限制) · [MIT](./LICENSE)

![今日重现页面，展示三条历史收藏、保存意图、推荐理由与关联证据](./docs/assets/today-recall.png)

*截图使用预置演示数据。首页默认每批最多推荐 3 条，你可以打开、推迟、标记已消化、反馈「这次没用」或归档。*

## 从收藏到找回

| 在 Chrome 中收藏 | 在知识库中搜索 |
| :--- | :--- |
| <a href="./docs/assets/chrome-extension-popup.png"><img src="./docs/assets/chrome-extension-popup.png" width="400" alt="拾忆插件提取 pgvector 文档正文并记录保存意图"></a> | <a href="./docs/assets/hybrid-search.png"><img src="./docs/assets/hybrid-search.png" width="400" alt="搜索 HNSW 和 RRF，查看关键词和语义命中片段"></a> |

插件优先保存选区，没有选区时提取已渲染的正文。也可以在 Web 端直接记笔记、保存链接或导入文件。新内容进入收件箱，后台处理完成后即可搜索。点击搜索结果可以查看原文、自己的备注、AI 摘要和关联记忆。

## 快速开始

需要 Python 3.11+、[uv](https://docs.astral.sh/uv/)、Node.js（建议 22.13 以上的 22.x 或 24.x）、npm 和 Docker Compose v2 或更新版本。以下命令适用于 macOS / Linux，首次安装需要联网。

**默认使用模拟模型**，无需 API Key，可以体验采集、后台处理和反馈流程。摘要取自原文片段，向量由文本哈希生成。要体验语义检索和模型撰写的推荐理由，请在首次建库前配置真实模型。

<details>
<summary>配置真实模型与数据隐私</summary>

执行下方的 `cp` 命令后暂停，先编辑根目录的 `.env`，再继续安装。

- 将 `USE_FAKE_PROVIDERS` 设为 `false`。分别填写兼容 OpenAI 接口的 `LLM_BASE_URL`、`LLM_API_KEY`、`LLM_MODEL` 和 `EMBEDDING_BASE_URL`、`EMBEDDING_API_KEY`、`EMBEDDING_MODEL`。
- `EMBEDDING_DIM` 必须与模型输出一致。已有数据时，换向量模型需要重建向量，改变维度还需要迁移表结构。建议用新库试用，避免混用不同模型的向量。
- 使用外部模型时，收藏内容、保存意图或查询可能发送给服务商。请勿提交 `.env` 或用敏感资料试验。

</details>

**首次安装**（在新目录中克隆，已有配置请保留原 `.env`）

```bash
git clone https://github.com/KAIWENLUO-Kevin/ai-memory-layer.git
cd ai-memory-layer
cp -n .env.example .env
docker compose up -d --wait db
npm --prefix web ci
cd backend
python3 -m venv .venv
source .venv/bin/activate
uv pip install -r pyproject.toml --extra dev
alembic upgrade head
cd ..
```

**启动服务**。分别打开三个终端，都从仓库根目录运行。API 没有用户鉴权，请仅在本机使用。

```bash
# 终端 1 · API
cd backend && source .venv/bin/activate
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

```bash
# 终端 2 · 后台处理
cd backend && source .venv/bin/activate
python -m app.workers.ingestion_worker
```

```bash
# 终端 3 · Web
npm --prefix web run dev
```

打开 [拾忆](http://127.0.0.1:3000)，点击「快速录入」保存一条笔记。等收件箱显示「已就绪」，用正文中的关键词搜索。要从网页收藏，在 Chrome 的 `chrome://extensions/` 开启开发者模式，选择「加载已解压的扩展程序」，加载仓库下的 `extension/`，然后在普通网页上点击拾忆图标。

**首页还没有推荐？** 普通新收藏默认满 3 天后才参与排序，推迟到期的内容可以提前进入候选。新库可以先试收件箱和搜索，也可以用下面的样本直接体验回顾。

<details>
<summary>在独立演示库中体验「今日重现」</summary>

仅适用于上面的默认本机 Compose 配置。停止终端 1 和 2，保留数据库和 Web。另开终端，从仓库根目录执行。命令先创建独立的 `memory_e2e` 库，若同名库已存在就会停止，请勿删除或覆盖已有库。

```bash
docker compose exec -T db createdb -U memory -T template0 memory_e2e && (
  set -e
  cd backend
  source .venv/bin/activate
  export USE_FAKE_PROVIDERS=true EMBEDDING_DIM=1536 PYTHONPATH=.
  export DATABASE_URL="$(sed -n 's|^DATABASE_URL=\(.*\)/memory$|\1/memory_e2e|p' ../.env.example)"
  test -n "$DATABASE_URL"
  python - <<'PY'
from app.core.db import engine
with engine.connect() as conn:
    name = conn.exec_driver_sql("SELECT current_database()").scalar()
    tables = conn.exec_driver_sql("SELECT 1 FROM pg_tables WHERE schemaname='public'").first()
    if name != "memory_e2e" or tables:
        raise SystemExit("演示需要一个全新的 memory_e2e 空库")
PY
  alembic upgrade head
  python tests/seed_e2e.py check
  python tests/seed_e2e.py seed
  uvicorn app.main:app --host 127.0.0.1 --port 8000
)
```

看到 `Seeded 13 fixtures` 并且 API 启动后，重新加载首页。你会看到 3 条推荐，包括「pgvector · 到期复习」。试试「推迟」，再搜索 `pgvector`。样本含一条模拟失败记录，内容与截图不同。演示期间没有常驻 Worker，请勿录入个人资料。

按 Ctrl+C 停止演示 API，重新启动原来的终端 1 和 2，刷新页面即可回到个人库。演示数据保留在独立库中，按需参阅[隔离库清理步骤](./docs/handoffs/005-handoff.md)。

</details>

## 设计取舍

```mermaid
flowchart LR
    C[Chrome 插件] --> A[FastAPI]
    W[Next.js] --> A
    A --> D[(PostgreSQL + pgvector)]
    D <-->|任务与结果| B[Worker]
    B --> M[模型服务]
    A -->|查询向量与推荐理由| M
```

**为什么把保存意图单独存？** 「下次排查查询延迟时再读」是用户写的，模型推测的用途可能不同。两者分字段保存，检索时也会匹配用户的原话。

<details>
<summary>查看详情页中的保存意图、AI 摘要与关联记忆</summary>

![记忆详情页，左侧分别展示保存意图与模型输出，右侧列出关联记忆](./docs/assets/memory-detail-graph.png)

</details>

**模型响应慢时，任务会一直占用数据库连接吗？** [Worker](./backend/app/workers/ingestion_worker.py) 用 `FOR UPDATE SKIP LOCKED` 领取任务，跳过其他进程已锁定的行。领取后先提交事务，再调用模型。写回时重新核对租约，避免较早的请求晚返回，覆盖新结果。

**为什么带筛选条件的搜索走另一条路径？** 如果先取全库最相似的 200 个片段再过滤，可能没有一个带所选标签。[搜索服务](./backend/app/services/search.py) 会先筛选，再逐块计算向量距离。这样多花一些计算时间，但能避免过早丢掉符合条件的笔记。最后用 RRF 合并 pgvector 向量检索与 PostgreSQL 关键词检索的排名。

**推荐理由能信到什么程度？** [排序逻辑](./backend/app/services/recall/ranking.py) 根据近期内容的相关性、时间、保存意图和反馈选出候选。模型负责解释，[服务端校验引用 ID](./backend/app/services/recall/__init__.py)，越界或调用失败时改用模板。校验能限制引用范围，无法保证解释中的每句话都符合原文。

## 评测结果

[固定回归集](./evals/README.md) 包含 30 条记忆、20 条查询和 8 个回顾场景。下表来自[真实模型测试记录](./docs/PROGRESS.md)，使用 SiliconFlow 的 DeepSeek-V3 和 BGE-M3（1024 维）。检索测试将 `SEARCH_MIN_DENSE_SIMILARITY` 从默认的 `0.30` 调至 `0.50`。

| 任务 | 样本 | 结果 |
| --- | --- | --- |
| 找回相关记忆 | 17 条正向查询 | Recall@5 和 MRR@5 均为 1.00 |
| 拒绝无关查询 | 3 条负向查询 | 3 条均未返回结果 |
| 每日回顾 | 8 个场景 | 8 个通过，P95 为 10.11 秒 |

20 条查询的搜索延迟 P95 为 692 毫秒。样本用于发现版本回归，无法据此推断开放网页上的准确率或延迟。

<details>
<summary>运行自动化测试和离线评测</summary>

保持 PostgreSQL 运行。从仓库根目录执行。[v0.5.0-spec005 测试记录](./docs/handoffs/005-handoff.md) 包含 81 项 Web 与插件测试、172 项后端测试。离线评测使用模拟模型，结果与上表不同。

```bash
npm --prefix web run test
cd backend && source .venv/bin/activate
pytest -q
python -m app.evals.run --suite all --provider fake
```

</details>

## 已知限制

- 搜索 `HNSW` 时，只有 `HTTP` 的笔记也可能出现。两个缩写共享词首的字符片段，足以让 `pg_trgm` 的模糊匹配分数超过当前阈值。后续会补充缩写负例，比较调整前后的误召和漏召。
- 中文笔记偶尔会得到英文摘要，模型也可能遗漏原文的限定条件。详情页保留原文，方便核对。
- 快速录入时切换模式可能丢失草稿。

[架构与数据模型](./docs/ARCHITECTURE.md) · [开发与审查流程](./docs/DEV_FRAMEWORK.md) · [版本记录](./docs/PROGRESS.md)
