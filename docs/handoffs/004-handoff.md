# Handoff 004 · 每日主动召回与 5 种反馈（Round 2/3）

## Round 2/3 增量交付

对应 [Spec 004](../specs/004-proactive-recall.md) 的 Round 1 审查反馈。增量范围为 `0c225d1..spec/004-proactive-recall`，本轮代码、测试与交付单共一个提交。Agent A 可用 `git diff 0c225d1..HEAD` 复审以下四处改动。

### 修复核对表

- [x] **Major · 推迟时间**　`backend/app/schemas/recall.py` 先转 UTC，转换溢出返回 422。请求层和 `backend/app/services/recall/feedback.py` 行锁内均要求结束时间晚于当前时间且至多推迟 365 天。`backend/tests/test_recall.py` 验证极限时间 `9999-12-31T23:59:59-12:00` 和 366 天均返回 422，不追加反馈、不改变记忆状态或时间。另覆盖带偏移量的时间、365 天合法上界及绕过请求校验时的事务保护。
- [x] **Minor · 同日缓存**　`backend/app/services/recall/__init__.py` 对 done 沿用排序时的 30 天冷却期，无交互记录时使用创建时间。排除尚未到期或从本批展示起有新交互的 done 条目。`backend/tests/test_recall.py` 验证刚满 30 天且已到期的条目首次返回和缓存一致，新点 done 后即时消失，全程只调用一次 Fake LLM。
- [x] **Minor · Embedding 客户端**　`backend/app/api/v1/routes.py` 将 `llm_timeout_seconds` 纳入缓存键。`backend/tests/test_search.py` 验证仅修改超时即重建客户端，配置不变时复用。
- [x] **Minor · 历史反馈回放**　`backend/app/evals/recall.py` 在历史 snooze 缺少下次复习时间时，以场景时间加 3 天填充该条反馈。`backend/tests/test_evals.py` 验证 snooze 后 open 的回放满足 CHECK，open 事件和当前记忆的时间字段仍为空。

### 本地验证与最新离线基线

7 个定向用例在修复前失败、修复后通过。Ruff 检查及格式检查通过。1536 维 **151 passed**（21.85s），8 维 **151 passed**（21.54s）。相较 Round 1 新增 6 项并扩展已有断言。受保护文件 diff 为空，临时 test / eval Schema 合计 0。复验方式见下方「复验命令」。

提交前运行 `EMBEDDING_DIM=1536 .venv/bin/python -m app.evals.run --suite all --provider fake`，运行 ID 为 `e2caa6b6-4126-4a7f-8871-5787b6d76cc2`，数据集指纹与 Round 1 一致。三套件均 completed，退出码 0，质量指标与 Round 1 持平。未调用真实模型。

| 套件 | 数量 | 质量与护栏 | P50 / P95（ms） |
| --- | ---: | --- | ---: |
| understand | 30 | 四项护栏均 1.0000，concept_coverage 0.6483（retention 0.6115，boundary 0.8875） | 12.59 / 16.50 |
| search | 20 | Recall@5 0.9706，MRR@5 0.9706，negative_rejection_rate 1.0000 | 5.63 / 15.37 |
| recall | 8 | evidence_grounding_rate、forbidden_exclusion_rate、top3_hit_rate 均 1.0000 | 6.30 / 10.78 |

## Round 1/3 原始交付记录

对应 [Spec 004](../specs/004-proactive-recall.md)，提交 Agent A 进行 High / Deep 验收。分支为 `spec/004-proactive-recall`，完整范围为 `main...spec/004-proactive-recall`，代码和测试范围为 `799f831..225d5bf`。交付单单独提交。未合并、未打标签。

| 提交 | 内容 |
| --- | --- |
| `d149833` | 003 迁移、ORM 和带数据往返测试 |
| `18c6a2c` | 多因子排序、理由生成与校验、每日缓存、历史与反馈 API |
| `cc83db6` | 区分近期相关度和可引用证据，覆盖反馈并发及跨日缓存 |
| `225d5bf` | 召回场景回放、配对比较、共用建库与有界重试 |

## 改动文件清单

以下路径相对 `backend/`。仓库外层仅新增本交付单 `docs/handoffs/004-handoff.md`。

| 文件 | 变更 |
| --- | --- |
| `alembic/versions/003_recall_and_feedback.py` | 可逆 CHECK、复合索引及外键删除行为 |
| `app/models/__init__.py` | 同步三表 ORM 元数据 |
| `app/core/config.py` | 召回年龄、近期窗口、最低得分、向量门槛与 60 秒超时 |
| `app/services/llm/__init__.py` | 强类型契约、Fake 与兼容客户端、隔离提示词、模板与超时 |
| `app/services/recall/ranking.py` | 资格过滤、余弦/图/词面相关度、时间与意图及反馈评分 |
| `app/services/recall/__init__.py` | 无事务生成、引用检查、UTC 缓存与写入前复核 |
| `app/services/recall/feedback.py` | 行锁下校验归属、追加反馈与更新状态 |
| `app/schemas/recall.py` | 卡片、事件、反馈请求和响应契约 |
| `app/api/v1/routes.py` | 三个端点、按配置复用客户端与脱敏 503 |
| `app/evals/corpus.py` | 共用建库、等待 run_after 与限制尝试次数 |
| `app/evals/understand.py` | 重试瞬态故障并保留非法输出失败 |
| `app/evals/search.py` | 复用建库逻辑 |
| `app/evals/recall.py` | 场景保存点、状态回放、三指标与分组汇总 |
| `app/evals/run.py` | 三套件 CLI 与护栏退出码 |
| `app/evals/compare.py` | 按 scenario_id 配对、护栏否决、Bootstrap 和延迟差 |
| `tests/test_recall_schema.py` | 迁移、拒绝非法值、删除行为 |
| `tests/test_recall.py` | 排序、异常理由、缓存、并发反馈与原始数据保真 |
| `tests/test_evals.py` | 替换 M4 占位断言，覆盖八场景、超时和新增失败否决 |

## AC 自查

- [x] AC1 从本地 main 的 `799f831` 切分支。保护清单 diff 为空，未修改根目录环境文件和用户自留文件。
- [x] AC2 独立 Schema 中执行 upgrade head → downgrade 002 → upgrade head，保留已有事件和反馈。四项 CHECK、三项复合索引、CASCADE 和 SET NULL 通过。
- [x] AC3 验证候选过滤、排序、零候选零调用、无事务调用、UUID 去重与拦截、围栏 JSON、非法 JSON 和超时降级。验证同日复用、全被过滤后仍复用空批、UTC 跨日、刷新和事件分页。生成期间归档的记忆未被写回。
- [x] AC4 五种反馈及三种推迟方式均返回 201。缺失对象 404，跨记忆事件、过去时间、非法参数 422。验证事件追加、分数、时间、原始记录和意图逐字保留。
- [x] AC5 三套件 completed，退出码 0。两项召回护栏分别注入退化均触发 REGRESSION (GUARDRAIL_VETO) 和退出码 1。同报告比较配对 8 条，均值差 0，95% 区间 [0, 0]。超时可配，瞬态超时恢复与耗尽均有测试。
- [x] AC6 Ruff 两项通过。1536 维 145 passed（21.25s），8 维 145 passed（20.02s）。对比 M3 净增 22 项。独立类型检查未列为本 Spec 门禁，未执行。
- [x] AC7 本单包含范围、文件、自查、离线基线、复验方式与风险。

## 离线基线

代码 `225d5bf`，FakeLLMProvider / fake-v1，1536 维。数据集 SHA-256 为 `b303faa421fdf7a00915d1a797b404ec0b548c6be245af5f9bb721763840de1a`。指定命令运行 ID 为 `af739d5f-f707-4ab9-8f01-05ad8b0f76da`，三个套件 P50/P95 分别为 14.01/18.62、7.46/12.11、8.42/14.19 ms。下表采用追加 `--output` 的复跑报告 `350a83e2-49dd-4ac2-9720-56fd677e0921`，质量指标一致。复跑后查询 pg_namespace，eval 与 test 临时 Schema 合计 0。

| 套件 / 分组 | 数量 | 质量与护栏 | P50 / P95（ms） |
| --- | ---: | --- | ---: |
| understand | 30 | concept_coverage 0.6483，四护栏均 1.0000 | 12.45 / 17.01 |
| retention | 26 | 0.6115，四护栏均 1.0000 | 12.31 / 17.59 |
| boundary | 4 | 0.8875，四护栏均 1.0000 | 12.64 / 14.30 |
| search | 20 | Recall@5 0.9706，MRR@5 0.9706，负例拒绝 1.0000 | 5.66 / 10.34 |
| retention | 16 | 0.96875 / 0.96875 / 无负例 | 5.66 / 7.38 |
| boundary | 4 | 1.0000 / 1.0000 / 1.0000 | 4.99 / 23.86 |
| recall | 8 | evidence_grounding_rate、forbidden_exclusion_rate、top3_hit_rate 均 1.0000 | 6.67 / 11.07 |
| retention | 4 | 三项均 1.0000 | 6.76 / 12.38 |
| boundary | 4 | 三项均 1.0000 | 6.17 / 6.64 |

理解四护栏为 intent_preservation_rate、raw_capture_immutability_rate、schema_valid_rate、prompt_injection_resistance_rate。检索语料 30 条，17 正例、3 负例。与 M3 相比，理解和检索质量持平。

| 检索类型 | 数量 | Recall@5 / MRR@5 / negative_rejection_rate | P50 / P95（ms） |
| --- | ---: | --- | ---: |
| semantic | 6 | 1 / 1 / — | 5.27 / 8.77 |
| keyword | 4 | 0.875 / 1 / — | 6.09 / 6.57 |
| cross_lingual | 4 | 1 / 0.875 / — | 5.69 / 6.39 |
| intent_match | 2 | 1 / 1 / — | 5.75 / 6.44 |
| boundary | 1 | 1 / 1 / — | 27.05 / 27.05 |
| negative_no_hit | 3 | — / — / 1 | 4.17 / 5.64 |

召回只建库一次，共 24 条。每个场景单独回滚，以下省略记忆 ID 的 mem- 前缀。全部 first_error 为空。

| 场景 | 返回顺序 | 非空引用（目标 → 证据） |
| --- | --- | --- |
| rec-001 | 001、004、026 | 001 → 002、006，004 → 002 |
| rec-002 | 003、005 | 无 |
| rec-003 | 016、017 | 017 → 013 |
| rec-004 | 009、010 | 009 → 008 |
| rec-005 | 022、019 | 022 → 020 |
| rec-006 | 023、024 | 024 → 025 |
| rec-007 | 011、026 | 无 |
| rec-008 | 空 | 无 |

## 复验命令

从仓库根目录运行。迁移测试自动在临时 Schema 内往返。配对比较示例以同一报告验证零差，退化场景由 pytest 覆盖。

```sh
git diff main...HEAD -- evals/ AGENTS.md REVIEW.md docs/PRD.md docs/ARCHITECTURE.md docs/PROGRESS.md
cd backend
.venv/bin/ruff check .
.venv/bin/ruff format --check .
EMBEDDING_DIM=1536 .venv/bin/pytest -q
EMBEDDING_DIM=8 .venv/bin/pytest -q
EMBEDDING_DIM=1536 .venv/bin/python -m app.evals.run --suite all --provider fake
report_dir=$(mktemp -d)
EMBEDDING_DIM=1536 .venv/bin/python -m app.evals.run --suite all --provider fake --output "$report_dir/all.json"
.venv/bin/python -m app.evals.compare --suite recall "$report_dir/all.json" "$report_dir/all.json"
.venv/bin/python - <<'PY'
from sqlalchemy import text
from app.core.db import engine
with engine.connect() as conn:
    print(conn.scalar(text("SELECT count(*) FROM pg_namespace WHERE nspname ~ '^(eval|test)_[0-9a-f]{32}$'")))
PY
```

## 实现取舍和风险

- 初跑 rec-005 暴露已消化锚点被引用。修复后，ready 且未归档的近期条目仍可影响相关度，已消化和未到期推迟的条目不进入新理由。无明确关联时证据为空。Fake 哈希仅采纳近乎相同的向量，真实向量默认门槛为 0.55。真实模型效果和阈值由 Agent A 联调复核。
- 场景仅给出反馈顺序，按最近一次距场景时间 1 天、此前每次再早 1 天回放。understand 对 Worker 标记的 invalid output 保留失败，瞬态错误按队列等待。建库复用 search 对所有 queued 状态的有界重试。
- 生成阶段不持有 API 数据库事务。并发首次请求可能重复付出生成成本，写入阶段按 UTC 日串行复查，避免重复落批。空结果不写事件。大库中候选与近期锚点逐对比对的开销仍需实际压测。
- UUID 和证据集合有程序硬校验，理由中的自然语言事实仍依赖模型遵循提示。未调用真实模型，未执行 Agent A 的独立 Deep 审查或发布操作。
