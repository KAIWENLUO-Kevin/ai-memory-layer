# Handoff 003 混合检索与 Memory Graph 自动关联（Round 1/3）

- 对应 [Spec 003](../specs/003-hybrid-search-and-graph.md)，High 风险，提交 Agent A 进行 Deep 三视角验收。
- 分支为 `spec/003-hybrid-search-and-graph`。完整范围为 `0630edb..spec/003-hybrid-search-and-graph`，实现范围为 `0630edb..28caa2e`，其后单独提交本交付单。
- `2c3ffd3` 增加迁移、模型、配置与维度检查。追踪迁移的测试覆盖两种索引路径。
- `c1e6df5` 实现上下文嵌入、RRF、异步关联、双向查询与相关测试。
- `28caa2e` 接通检索评测、配对比较与 M2 三项修复。

## 改动文件

下表路径均相对 `backend/`，另有仓库根目录下的 `docs/handoffs/003-handoff.md`。

| 文件 | 改动 |
| --- | --- |
| `alembic/versions/002_search_and_graph.py` | pg_trgm、HNSW、队列与边约束、外键及回滚 |
| `app/models/__init__.py` | 对齐索引与约束，复用规范化边表达式 |
| `app/core/config.py`、`app/core/db.py` | 检索与关联配置，运行时核对列维度 |
| `app/workers/ingestion_worker.py` | 启动校验、上下文前缀、优先调度、事务入队、租约与失败隔离 |
| `app/services/capture.py` | 默认返回 understand 任务 |
| `app/services/llm/__init__.py` | 关联协议、结构校验、离线实现与隔离指令 |
| `app/services/graph.py` | 均值向量初筛、候选白名单、强度去重、写边与双向批查 |
| `app/services/search.py` | 两路阈值、记忆级排名、RRF、片段与关联摘要 |
| `app/schemas/search.py`、`app/schemas/capture.py`、`app/api/v1/routes.py` | 请求校验、响应模型、搜索和关联路由及 Provider 注入 |
| `app/evals/isolation.py`、`app/evals/understand.py` | 共用隔离事务与清理路径 |
| `app/evals/loader.py`、`app/evals/run.py` | JSONL 逐行读取、输出路径保护、套件选择与汇总 |
| `app/evals/search.py`、`app/evals/compare.py` | 全库检索、分组统计、同题配对与置信区间 |
| `tests/test_schema.py`、`tests/test_worker.py` | 迁移往返与维度测试，M1 重跑断言显式定位 understand |
| `tests/test_graph.py`、`tests/test_providers.py` | 失败隔离、租约抢占、数据库约束、双向关联及模型输出校验 |
| `tests/test_search.py`、`tests/test_evals.py` | 固定向量与稀疏检索、API、评测 CLI、配对与遗留回归 |

## AC 自查

- [x] AC1 从本地 main 的 `0630edb` 切出指定分支。受保护路径无差异，未合并、推送或打标签。
- [x] AC2 在隔离 Schema 执行 head → 001 → head。核对四个 GIN、HNSW、调度索引、级联外键与唯一约束，模拟列维度不匹配及 2001 维跳过 HNSW 后再回滚。降级保留公共扩展。
- [x] AC3 验证中文短语、跨词序代码与数字、标题、意图、标签、摘要、最佳正文块、双路融合与并列排序、负查询、状态与标签过滤、422 和脱敏 503。上下文只进入向量输入。
- [x] AC4 验证 understand 优先和活动 link 防重、无候选不调模型、无事务模型调用、虚假 ID、自环、弱边、重复边与数量限制、双向查询、失败重试及旧租约成功和失败均无法覆盖新结果。原始证据和意图保持不变。
- [x] AC5 search 完成 20 题，限制查询数仍建库 30 条。比较器校验指纹、重复 ID、配对集合及正负指标。三项 Minor 均有回归用例，覆盖连接失效、同文件祖先路径与 U+2028/U+2029。实查临时 Schema 共 0 个。
- [x] AC6 Ruff 检查通过，38 个 Python 文件格式通过。1536 维 104 passed（6.85 秒），8 维 104 passed（6.44 秒）。原 search 占位断言已改验完成态，recall 继续验占位态。
- [x] AC7 本交付单记录实现范围、基线、复验步骤及待验风险。

## 离线基线

在 `28caa2e` 以 FakeLLMProvider、fake-v1、1536 维运行 all，运行 ID 为 `7bacf9bb-59cd-4b35-a950-9659f1fdb4b1`。数据集 SHA-256 为 `b303faa421fdf7a00915d1a797b404ec0b548c6be245af5f9bb721763840de1a`。

| 套件 | 数量 | 结果 | P50 / P95 |
| --- | ---: | --- | --- |
| understand | 30 | completed，意图保真、原始证据不可变、结构合法、抗注入均 1.0000，概念覆盖 0.6483 | 10.29 / 13.74 ms |
| search | 20 | completed，17 条正例 Recall@5 0.9706、MRR@5 0.9706，3 条负例 NegRej 1.0000 | 5.69 / 6.70 ms |
| recall | 8 | not_implemented，留给 M4 | — |

理解覆盖与 M2 一致，retention 0.6115，boundary 0.8875。检索同一实现独立复跑，20 题质量指标全相同，三项配对差值的 95% Bootstrap 区间均为 [0, 0]。该复跑仅验证确定性。

开发初版仅按词组相似度与精确命中打分，长查询共享年份等单个词即可误入。加入英文词与中文相邻双字覆盖，对至少四个词项却只命中零或一个的模糊匹配将相似度平方。相对初版，q-005 与 3 条负例改善，q-007 的目标 mem-018 从首位降到第二位，q-002 仍漏掉 mem-004。小样本差异未达统计显著。没有调整 Golden Set、Fake 向量算法或契约默认阈值。

## 复验命令

在仓库根目录运行，使用原 Compose 数据库和 `backend/.venv`。测试与 Eval 自行迁移临时 Schema。

```bash
git branch --show-current
git diff main...HEAD -- evals/ AGENTS.md REVIEW.md docs/PRD.md docs/ARCHITECTURE.md docs/PROGRESS.md
git diff --check main...HEAD
docker compose up -d --wait db
cd backend
.venv/bin/ruff check .
.venv/bin/ruff format --check .
EMBEDDING_DIM=1536 .venv/bin/pytest -q
EMBEDDING_DIM=8 .venv/bin/pytest -q
EMBEDDING_DIM=1536 .venv/bin/python -m app.evals.run --suite all --provider fake
reports=$(mktemp -d)
EMBEDDING_DIM=1536 .venv/bin/python -m app.evals.run --suite search --provider fake --output "$reports/a.json"
EMBEDDING_DIM=1536 .venv/bin/python -m app.evals.run --suite search --provider fake --output "$reports/b.json"
.venv/bin/python -m app.evals.compare --suite search "$reports/a.json" "$reports/b.json"
.venv/bin/python - <<'PY'
from sqlalchemy import text
from app.core.db import engine
with engine.connect() as conn:
    print(conn.scalar(text("SELECT count(*) FROM pg_namespace WHERE nspname ~ '^(test|eval)_[0-9a-f]{32}$'")))
PY
```

## 实现选择与待验风险

- 搜索 `total` 为截断后返回的条数。标签过滤采用任一标签匹配，和消费状态过滤取交集。配对升降按正例 Recall 优先、同分看 MRR，负例按拒识率。无适用样本的指标为 null。
- 为保证先按记忆聚合再取 Top-K，检索执行精确打分，可能扫描所有符合条件的块。HNSW 与 GIN 已建，未验证大库执行计划或压力下的延迟。旧块不会自动重嵌入，重跑 understand 后才会带上下文。
- 迁移不会自动清洗存量违规边或重复活动任务。现有库升级前应核查冲突。相反方向再次写同一对边时，以最近成功写入的语义方向和属性为准。
- 仅使用本地 PostgreSQL 和离线 Provider，未调用真实模型。Fake 向量由哈希生成，无法代表真实语义质量。真实模型 Recall@5 ≥ 0.85、负例及关联 Prompt 效果留给 Agent A 与人类联调验收。

## Round 2/3 增量交付

本轮仅修复 Agent A 首轮审查提出的 4 项 Major 和 6 项 Minor。增量范围为 `5bf0941..spec/003-hybrid-search-and-graph`，共一个提交 `fix(spec-003): address round 2 search, graph, provider and eval findings`，含本交付单。审查时可用 `git diff 5bf0941..HEAD -- backend/`。

### 修复核对表

- [x] Major 1 · `app/services/llm/__init__.py` 两条模型路径共用 `_strip_json_fence`，围栏 JSON 可以解析，关联强度为字符串仍被严格拒绝。
- [x] Major 2 · `app/services/search.py` 分别统计 ASCII 标识符和中文相邻双字，中文完整短语保留精确命中。短标识符在全文和模糊评分之前检查边界，避免下划线分词误报。C++、A/B 测试、AI 绘画、os、io 均覆盖正反例。
- [x] Major 3 · `app/schemas/search.py` 标签去空白后每项 1–100 字符、最多 20 项，消费状态最多 4 项。违规返回 422，未调用嵌入服务。
- [x] Major 4 · `app/services/search.py` 无过滤时用余弦距离 KNN 取最多 `max(candidate_k * 8, 200)` 个块。指定标签或消费状态时先过滤再精确打分，205 个更近的无关块不会挤掉合格结果。`app/services/graph.py` 绑定源均值向量，缺失时返回空候选，按距离取最多 `max(link_candidate_k * 8, 64)` 个块后按记忆聚合。
- [x] Minor 1 · `app/evals/run.py` 对目标自身及祖先检查 samefile，模拟大小写别名直指根目录和子路径均被拒绝。
- [x] Minor 2 · 图谱在聚合前逐块排除非法距离。零向量和有效块共存时保留有效候选，检索同样排除 NaN。
- [x] Minor 3 · 图谱批量 upsert 按规范无向 ID 对排序。测试检查实际编译出的插入顺序。
- [x] Minor 4 · 关联理由最多 500 字符，关联上下文校验错误隐藏输入。
- [x] Minor 5 · `app/api/v1/routes.py` 按端点、SecretStr 密钥、模型和维度缓存一个真实嵌入 Provider。离线替身验证复用、配置切换与缺凭证脱敏 503。
- [x] Minor 6 · `app/evals/search.py` 根据数据库时钟等待 understand 的 run_after，沿用任务的 max_attempts。覆盖瞬时失败后成功及持续失败达到三次上限，验证 1 秒、2 秒退避。

增量测试位于 `backend/tests/test_providers.py`、`test_search.py`、`test_graph.py`、`test_evals.py`。上表实现路径相对 `backend/`。沿用 Round 1 复验命令。

### 本轮验收与离线基线

提交前执行 Ruff 检查与格式检查，38 个文件通过。1536 维 123 passed（12.53 秒），8 维 123 passed（11.91 秒）。数据库临时 Schema 残留 0 个，受保护路径无差异。

1536 维 Fake Provider 全套件运行 ID 为 `2eac3100-641c-4bb5-b375-3a0b1223eb9f`。数据集指纹与 Round 1 一致。

| 套件 | 结果 | P50 / P95 |
| --- | --- | --- |
| understand | 30 条 completed，四项护栏均 1.0000，概念覆盖 0.6483 | 11.55 / 15.18 ms |
| search | 20 条 completed，Recall@5 0.9706，MRR@5 0.9706，NegRej 1.0000 | 5.58 / 7.40 ms |
| recall | 8 条 not_implemented，仍属 M4 | — |

用 `compare --suite search` 配对比较修改前 `5bf0941` 与本轮工作树的独立检索报告，20 题持平、0 改善、0 退化。17 条正例和 3 条负例的三项指标均值差及 95% 区间均为零。q-002 的漏召和 q-007 的次位命中仍在。

在 8 维隔离 Schema 里临时关闭顺序扫描与显式排序偏好，EXPLAIN 显示无过滤搜索和图谱都可用 `ix_memory_chunks_embedding_hnsw`，带标签过滤的检索走精确路径。实际计划由 PostgreSQL 选择。KNN 有限窗口可能被同一记忆的多个块占用，过滤后精确打分的耗时随合格块数增长。本轮未做大库压测、并发死锁压力测试或真实模型联调。
