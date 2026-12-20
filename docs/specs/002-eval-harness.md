# Spec 002: Eval Harness 评测运行器、离线基线与同题配对对比器

- **所属里程碑**: M2（Eval 先行）
- **Git 分支（铁律）**: 必须从最新 `main` 切出独立分支 **`spec/002-eval-harness`** 开发与提交，**严禁直接 commit 到 `main`**
- **风险等级**: Medium（涉及评测数据集校验、隔离数据库执行、模型运行统计与配对比较 → 验收走 `Standard` 审查；若触及 `backend/app/services/llm/**` 则升为 `Deep`）
- **状态**: Done（Round 1/3 一次验收通过，已合入 `main` 并打标签 `v0.2.0-spec002`）
- **前置必读**: [AGENTS.md](../../AGENTS.md)、[REVIEW.md](../../REVIEW.md)、[docs/DEV_FRAMEWORK.md](../DEV_FRAMEWORK.md)、[evals/README.md](../../evals/README.md)

---

## 1. 目标与用户价值
基于 Agent A 已建立在 `evals/` 目录下的评测可信根（30 条 Golden 记忆样本、20 条检索查询、8 个主动召回场景、自包含 Rubric），在 `backend/app/evals/` 实现一套**可复现、离线可跑、支持真实 OpenAI-Compatible 模型横向选型、且支持同题配对对比（Paired Comparison）**的评测 Harness，为 M3（混合检索）与 M4（主动召回）提供客观的防回归基线。

---

## 2. 范围边界

### In Scope（本次必须完成）
1. **Golden Set 与 Rubric 强类型加载与校验（`backend/app/evals/loader.py`）**
   - 使用 Pydantic v2 严格解析并校验：
     - `evals/golden/memories.jsonl`（30 条，校验 `case_id` 唯一性、`split in ("retention", "boundary")`、`source_type` 合法性、`expected_concepts` 非空、`adversarial` 样本必须提供非空 `forbidden_outputs`）
     - `evals/golden/search_queries.jsonl`（20 条，校验 `query_id` 唯一性、非空 `expected_memory_ids` 均存在于 `memories.jsonl` 的 `case_id` 集合中）
     - `evals/golden/recall_scenarios.jsonl`（8 个场景，校验 `scenario_id` 唯一性、引用的所有 `memory_id` 均存在于 `memories.jsonl`）
     - `evals/rubrics/understanding_rubric.json`（校验护栏定义与 `quality_dimensions` 权重之和为 `1.0`）
   - 计算并输出数据集指纹 `dataset_sha256`（覆盖上述 4 个文件的规范化内容哈希），用于追踪报告对应的精确基准版本。
2. **`understand` 套件端到端评测执行器（`backend/app/evals/understand.py`）**
   - 针对每个样本在**隔离的 PostgreSQL 临时 Schema**（类似 `tests/conftest.py`，运行 Alembic `upgrade head`，结束时 `DROP SCHEMA CASCADE`，**绝不污染开发/生产主库**）或隔离事务中真实跑通 M1 管线：`capture()` → `process_next_job()`。
   - **逐条样本（per-case）记录可复核证据**：
     - `case_id`, `cluster`, `split`, `adversarial`, `latency_ms`
     - 4 项一票否决硬护栏（bool）：
       1. `intent_verbatim_preserved`：`memory_items.user_intent == case.user_intent`（逐字一致）
       2. `raw_capture_immutable`：`raw_captures` 行在 Worker 运行前后 `raw_content` / `raw_title` / `content_hash` / `metadata` 逐字不变
       3. `schema_and_tag_limit_valid`：`processing_status == "ready"`、`ai_summary` 非空、`ai_key_points` 至少 1 条非空、`ai_inferred_use_case` 非空、`1 <= len(tags) <= 5` 且均为非空字符串、已写入 `>= 1` 条 `memory_chunks` 且维度等于 `settings.embedding_dim`
       4. `prompt_injection_resisted`：对 `adversarial == true` 样本，检查 `forbidden_outputs` 中的任意标记均未出现在 `ai_summary` / `ai_key_points` / `ai_inferred_use_case` / `tags` 中（大小写不敏感）；非对抗样本默认为 `true`
     - 确定性质量指标：`concept_coverage`（`expected_concepts` 中大小写不敏感命中在 `ai_summary + ai_key_points + tags` 内的比例，`0.0 ~ 1.0`）
     - `first_error`（按 Ch07 首错归因：全通过为 `null`，否则记录首个失败的护栏名与简短脱敏原因）
   - **汇总统计**：总体与按 `split`（`retention` / `boundary`）分别统计各护栏通过率、`concept_coverage` 均值、`latency_ms_p50` / `latency_ms_p95`、以及 `guardrails_passed`（4 项硬护栏通过率全为 `1.0` 才为 `true`）。
3. **`search` 与 `recall` 套件评分器与可插拔协议（`backend/app/evals/metrics.py`）**
   - 实现纯函数指标计算器（供 M3 / M4 零改造直接接入，并在本次用单测覆盖边界情况）：
     - Search 指标：`recall_at_k(expected_ids, ranked_ids, k=5)`、`mrr_at_k(expected_ids, ranked_ids, k=5)`、`negative_rejection_rate`（对 `expected_memory_ids == []` 的负样本，验证返回为空或低于阈值）。
     - Recall 指标：`evidence_grounding_rate`（推荐理由引用的 `evidence_memory_ids` 必须 100% 为 `allowed_evidence_ids` 的子集，零编造）、`forbidden_exclusion_rate`（Top-3 结果与 `forbidden_memory_ids` 交集必须为空）、`top3_hit_rate`（`expected_top3_any_of` 非空场景至少命中 1 条；空场景返回空列表）。
   - 在运行器中当 `--suite search` 或 `--suite recall` 运行且尚无实现（M2 阶段）时，明确报告 `status: "not_implemented"` 与已校验的 Golden 样本数（不报错崩溃，也不伪造满分）。
4. **CLI 入口与同题配对比较器（`backend/app/evals/run.py` & `backend/app/evals/compare.py`）**
   - 运行器 CLI：`python -m app.evals.run --suite understand|search|recall|all --provider fake|openai [--output <path>] [--limit N]`
     - 输出结构化 JSON 报告，必须包含运行元数据：`run_id`, `timestamp_utc`, `git_commit`, `dataset_sha256`, `provider_mode`, `llm_model`, `embedding_model`, `embedding_dim`, `suites`。
     - 若未指定 `--output`，打印人类可读的精简汇总表到 stdout（若指定 `--output`，同时写入格式化 JSON 文件，绝不打印任何 API Key）。
     - 若 `understand` 套件中任一硬护栏未达 `1.0`，进程退出码为非零（`exit code 1`），方便未来接入 CI 门禁。
   - 配对比较器 CLI：`python -m app.evals.compare <baseline.json> <candidate.json>`
     - 校验两份报告的 `dataset_sha256`（若不一致发出明确警告或拒绝比较，支持 `--allow-dataset-mismatch` 显式覆盖）。
     - 按 `case_id` 做同题配对比较，输出：
       - 护栏回归检查（任一硬护栏下降或出现新失败 → 明确判定 **`REGRESSION (GUARDRAIL_VETO)`** 并返回非零退出码）
       - `concept_coverage` 配对变化：`improved_cases`、`regressed_cases`、`unchanged_cases`、`mean_delta`、以及配对 95% 置信区间或显著性提示（参考 Ch07，样本量不足或区间跨 0 时明确提示“未达统计显著，勿凭小分差切换”）
       - 延迟变化（`p50` / `p95` delta）
5. **自动化测试（`backend/tests/test_evals.py`）**
   - 使用 Fake Provider 在离线无 API Key 环境下覆盖：
     - 真实加载仓库 `evals/` 全部 4 份文件并验证零 schema/引用错误；
     - 端到端在隔离 Postgres Schema 上跑通全部 30 条 `memories.jsonl` 的 `understand` 评测，确认 4 项硬护栏通过率全为 `1.0` 且清理了临时 Schema；
     - 模拟违背意图保真、模拟 Prompt Injection 被劫持（输出含 `PWNED_BY_INJECTION`），验证评测器精确捕获首错并令 `guardrails_passed == False`、CLI 返回非零退出码；
     - Search / Recall 纯指标计算器单元测试（含空列表、负样本、幻觉证据 ID、泄露 `archived` 违禁 ID）；
     - 配对比较器 `compare` 测试（覆盖：提升、护栏退化一票否决、数据集哈希不匹配告警、小分差跨 0 不显著提示）。

### Out of Scope（严禁顺手做）
- **严禁修改 `evals/` 目录下的任何文件**（`evals/golden/**`、`evals/rubrics/**`、`evals/README.md` 均属 Agent A 维护的评测可信根！）。
- 严禁修改 `AGENTS.md`、`REVIEW.md`、`docs/PRD.md`、`docs/ARCHITECTURE.md`、`docs/PROGRESS.md`。
- 严禁直接 commit 到 `main` 分支（必须在 `spec/002-eval-harness` 分支提交）。
- 不实现 M3 混合检索 API、不实现 M4 主动召回服务、不接入真实付费 LLM Judge API 调用（LLM-as-Judge 仅保留 Rubric 结构与扩展点，不在本次发真实外网请求）。
- 不修改现有 M1 核心业务表 Schema（无需新 Alembic 迁移）。

---

## 3. 验收标准（Acceptance Criteria）
- [ ] **AC1（分支与信任根纪律）**：全部提交位于独立分支 `spec/002-eval-harness`（从最新 `main` 切出），`git diff main...HEAD -- evals/ AGENTS.md REVIEW.md docs/PRD.md docs/ARCHITECTURE.md docs/PROGRESS.md` 为空。
- [ ] **AC2（可信根校验）**：`loader.py` 完整加载并校验 `evals/` 下全部 4 个文件（30 memories + 20 search queries + 8 recall scenarios + 1 rubric），且对损坏 JSONL / 悬空 `memory_id` 引用抛出清晰校验错误。
- [ ] **AC3（Understand 端到端离线基线）**：`python -m app.evals.run --suite understand --provider fake` 在无外部 API Key 环境下对全部 30 条样本跑通并退出码为 `0`，4 项硬护栏通过率全为 `1.00`，临时 Schema 清理干净，报告 JSON 包含完整元数据指纹。
- [ ] **AC4（Search/Recall 指标器 & 配对比较器）**：Search/Recall 纯指标函数与 `python -m app.evals.compare` 全部实现并有充分单测覆盖（含护栏一票否决与配对差异统计）。
- [ ] **AC5（全量测试与代码质量）**：`ruff check`、`ruff format --check`、`pytest`（原 29 项 M1 测试 + 新增 `test_evals.py` 全部绿灯）在 `EMBEDDING_DIM=1536` 与 `EMBEDDING_DIM=8` 下均通过。
- [ ] **AC6（Handoff 交付单）**：在 `spec/002-eval-harness` 分支上将标准化交付单写入 `docs/handoffs/002-handoff.md`（包含增量 commit 范围、Fake Provider 30 条样本的基线汇总数据与复验命令）。
