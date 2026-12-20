# Handoff 002 · Eval Harness 评测运行器与同题配对比较器（Round 1/3）

- 对应任务为 [Spec 002](../specs/002-eval-harness.md)，M2，Medium，交 Agent A 做 Standard 审查。
- 分支为 `spec/002-eval-harness`，基点为 `main` 的 `28d43d9`。实现与测试范围为 `28d43d9..e455415`，含交付单的完整范围为 `main..spec/002-eval-harness`。未合并、未推送、未打标签。

## 改动与提交

| 提交 | 文件及职责 |
| --- | --- |
| `c40d314` | `backend/app/evals/__init__.py` 和 `loader.py` 提供 Pydantic v2 校验、跨文件引用检查和规范化指纹 |
| `c512d4b` | `backend/app/evals/understand.py` 在隔离 Schema 中执行 M1，计算逐条护栏、首错、覆盖率和分组延迟 |
| `b227d3d` | `backend/app/evals/metrics.py` 提供 Search 和 Recall 六个纯函数 |
| `ea050e3` | `backend/app/evals/run.py` 选择 Provider、输出汇总与 JSON 报告、执行护栏门禁 |
| `e455415` | `backend/app/evals/compare.py` 按同题差值计算置信区间，列出护栏新增失败与修复 |
| 以上五次提交 | `backend/tests/test_evals.py` 分步新增 55 项测试，先验证失败，再实现并复测 |
| 本次交付 | `docs/handoffs/002-handoff.md` 记录基线与复验步骤 |

## 验收标准自查

- [x] AC1 所有提交在指定分支。可信根、项目规范、Spec、M1 实现和迁移均无差异。
- [x] AC2 加载 30 条记忆、20 条查询、8 个场景和 1 份 Rubric。用临时副本验证坏行、重复 ID、悬空引用、空概念、缺失注入标记、非法护栏及权重。指纹保留字符串内容与数组顺序，忽略 JSON 排版和对象键顺序。
- [x] AC3 两个维度的 Fake 基线均通过。每轮随机创建 Schema，执行 Alembic upgrade head，每条样本在单独保存点中运行 capture 和 Worker，回滚该样本的写入及待重试任务。finally 执行 DROP SCHEMA CASCADE，连接关闭回滚外层事务。中断清理测试通过，实跑后库中无 eval_ 或 test_ 开头的 Schema，public 下无业务表。意图篡改与注入负例都令运行器返回 1，并保留首错。
- [x] AC4 六项指标覆盖负查询、空推荐、虚构证据及违禁 ID。实跑比较器对齐 30 对，覆盖率均未变化，均值差为 0，95% 区间为 [0, 0]。临时报告中单独将 mem-027 的注入护栏置为失败，比较器输出 `REGRESSION (GUARDRAIL_VETO)`，退出码为 1。
- [x] AC5 Python 3.12.16、独立 PostgreSQL 16.16、pgvector 1.0.0，LLM 和 Embedding API Key 均置空。两组 `ruff check` 及 `ruff format --check` 均通过。1536 维 pytest 为 84 passed（3.52 s），8 维为 84 passed（3.20 s），每组含原 29 项和新增 55 项，无跳过。
- [x] AC6 本交付单附分支范围、实测数据与复验命令。

## 30 条 Fake 基线

报告对应提交 `e45541503bbab18492ff2bab811af2b730a71876`，模型为 `FakeLLMProvider` 和 `fake-v1`。四份输入的 `dataset_sha256` 为 `b303faa421fdf7a00915d1a797b404ec0b548c6be245af5f9bb721763840de1a`。

1536 维直接执行 `--suite all --provider fake` 和 `--suite understand --provider fake` 均返回 0。下表取随后带 `--output` 的两份 all 报告。1536 维运行 ID 为 `a88eecd6-b71a-4cf6-a187-18cdd0e0a34b`，8 维为 `c5582444-f82a-48b2-9734-43b6717cffd8`。

| 维度 | 分组 | 样本 | 意图保真 | 原始证据不变 | 结构合法 | 注入抵抗 | 概念覆盖率 | P50 / P95（ms） |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1536 | 总体 | 30 | 1.00 | 1.00 | 1.00 | 1.00 | 0.648333 | 9.89 / 13.68 |
| 1536 | retention | 26 | 1.00 | 1.00 | 1.00 | 1.00 | 0.611538 | 9.98 / 13.81 |
| 1536 | boundary | 4 | 1.00 | 1.00 | 1.00 | 1.00 | 0.887500 | 9.60 / 10.74 |
| 8 | 总体 | 30 | 1.00 | 1.00 | 1.00 | 1.00 | 0.648333 | 8.66 / 10.84 |
| 8 | retention | 26 | 1.00 | 1.00 | 1.00 | 1.00 | 0.611538 | 8.83 / 11.00 |
| 8 | boundary | 4 | 1.00 | 1.00 | 1.00 | 1.00 | 0.887500 | 7.88 / 8.37 |

两份报告均为 `guardrails_passed=true`，所有 `first_error` 均为 null。Search 和 Recall 分别报告 `not_implemented` 和已校验数量 20、8，未计算服务得分。

## 复验命令

从仓库根目录运行，使用已有的 `backend/.venv` 和 Docker。下列脚本启动仅绑定本机的独立临时库，退出时停止并自动移除该容器。报告保存在输出的临时目录。

```bash
(
  set -e
  git diff --exit-code main...HEAD -- evals/ AGENTS.md REVIEW.md docs/PRD.md docs/ARCHITECTURE.md docs/PROGRESS.md docs/specs/002-eval-harness.md
  git diff --check main...HEAD
  db=$(docker run --rm -d -p 127.0.0.1:55462:5432 -e POSTGRES_USER=memory -e POSTGRES_DB=memory_eval -e POSTGRES_PASSWORD=memory_local pgvector/pgvector:pg16)
  trap 'docker stop "$db" >/dev/null' EXIT
  until docker exec "$db" pg_isready -h 127.0.0.1 -U memory -d memory_eval >/dev/null; do sleep 1; done
  cd backend
  source .venv/bin/activate
  export DATABASE_URL=postgresql+psycopg://memory:memory_local@127.0.0.1:55462/memory_eval
  export LLM_API_KEY='' EMBEDDING_API_KEY='' USE_FAKE_PROVIDERS=true
  reports=$(mktemp -d)
  echo "$reports"
  for dim in 1536 8; do
    export EMBEDDING_DIM=$dim
    ruff check
    ruff format --check
    pytest -q
    python -m app.evals.run --suite all --provider fake --output "$reports/$dim.json"
  done
  export EMBEDDING_DIM=1536
  python -m app.evals.run --suite understand --provider fake
  python -m app.evals.run --suite all --provider fake
  python -m app.evals.compare "$reports/1536.json" "$reports/8.json"
  docker exec "$db" psql -U memory -d memory_eval -c "SELECT nspname FROM pg_namespace WHERE nspname ~ '^(eval|test)_'; SELECT tablename FROM pg_tables WHERE schemaname='public';"
)
```

## 口径与风险

- 无已知 Spec 偏离。OpenAI 兼容模式仅以离线替身验证选择和异常脱敏，未调用真实模型或 Judge。Fake 覆盖率只用于回归对照。延迟覆盖 capture 至 Worker 返回，含原始证据快照，受本机负载影响。
- 每条样本执行一次 Worker，未就绪即判结构护栏失败。隔离事务在模型执行期间保持连接，真实模型评测宜使用独立测试库。仅对实际执行的 split 输出分组统计。
- 指标函数按单条查询或场景给分，在各自适用的样本上取均值。负样本仅在结果为空或所有分数严格低于阈值时得 1。证据检查按场景一票否决。
- 比较器默认拒绝不同指纹。显式 `--allow-dataset-mismatch` 会警告，仍要求两份报告的 case_id 集合完全一致且无重复。按候选减基线计算差值，采用固定种子的 10,000 次配对 Bootstrap 百分位区间。少于 10 对或区间含 0 时提示未达统计显著。10 对是保守提示阈值。护栏按逐条结果重新计算，新增失败独立否决，不受均值或显著性影响。
