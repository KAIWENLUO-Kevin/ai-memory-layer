# Spec 004: Proactive Recall Engine（每日主动重现）与 5 种反馈动作闭环

- **所属里程碑**: M4（主动召回与个人价值模型闭环）
- **Git 分支（铁律）**: 必须从最新 `main` 切出独立分支 **`spec/004-proactive-recall`** 开发与提交，**严禁直接 commit 到 `main`**
- **风险等级**: **High**（涉及新 Alembic 迁移、`backend/app/services/recall/**` 排序与防幻觉推荐理由生成、LLM Prompt 与状态机更新 → 验收走 `Deep` 3 视角并行审查 + 核实去噪）
- **状态**: Done（Round 2/3 Deep 审查通过 + 真实模型 recall 8/8 全 1.0000 验通，已合入 `main` 并打标签 `v0.4.0-spec004`）
- **前置必读**: [AGENTS.md](../../AGENTS.md)、[REVIEW.md](../../REVIEW.md)、[docs/DEV_FRAMEWORK.md](../DEV_FRAMEWORK.md)、[docs/PRD.md](../PRD.md)、[docs/ARCHITECTURE.md](../ARCHITECTURE.md)、[evals/README.md](../../evals/README.md)、[evals/golden/recall_scenarios.jsonl](../../evals/golden/recall_scenarios.jsonl)

---

## 1. 目标与用户价值
打通 AI Memory Layer 最核心的差异化闭环——**“从收藏坟墓变成主动式记忆层”**：
1. **每日主动重现引擎（`GET /api/v1/recall/daily`）**：每天为用户精选最多 3 条最值得此刻回顾的历史记忆（**确定性多因子打分零 LLM 成本 → 受控 LLM 生成可解释推荐理由 + 程序强制防幻觉证据校验**），并支持同日幂等复用与按需强制刷新。
2. **5 种标准反馈动作闭环（`POST /api/v1/memories/{memory_id}/feedback`）**：记录不可变反馈事件（`open` / `snooze` / `done` / `not_useful` / `archive`），原子更新记忆消费状态、`next_review_at`、`last_interacted_at` 与 `resurface_score`，驱动后续重现排序持续适应用户个人价值判断。
3. **Eval 三套件全贯通与 M3 小改进收口**：将真实主动召回引擎接入 `run.py --suite recall` 与 `compare.py --suite recall`（验通 8 个黄金召回场景），同时收口 M3 真实联调沉淀的 2 项非阻塞改进（`LLM_TIMEOUT_SECONDS` 可配 + `evals/understand.py` 瞬时重试）。

---

## 2. 范围边界

### In Scope（本次必须完成）

#### 2.1 新 Alembic 迁移（`backend/alembic/versions/003_recall_and_feedback.py`）与模型同步
1. **`recall_events` 约束与索引加固**：
   - 增加 CHECK 约束 `ck_recall_surface`：`surface IN ('daily_home', 'search', 'context_sidebar')`。
   - 增加 CHECK 约束 `ck_recall_rank_positive`：`rank_position >= 1`。
   - 新增复合索引 `ix_recall_events_surface_shown` on `(surface, shown_at)`（加速同日幂等复用与历史查询）。
   - 将外键 `recall_events_memory_id_fkey` 升级为 `ON DELETE CASCADE`。
2. **`feedback_actions` 约束与索引加固**：
   - 增加 CHECK 约束 `ck_feedback_action`：`action IN ('open', 'snooze', 'done', 'not_useful', 'archive')`。
   - 增加 CHECK 约束 `ck_feedback_snooze_until`：`(action = 'snooze' AND snooze_until IS NOT NULL) OR (action <> 'snooze' AND snooze_until IS NULL)`。
   - 新增复合索引 `ix_feedback_actions_memory_created` on `(memory_id, created_at)`（加速单记忆近期反馈聚合）。
   - 将外键 `feedback_actions_memory_id_fkey` 升级为 `ON DELETE CASCADE`，`feedback_actions_recall_event_id_fkey` 升级为 `ON DELETE SET NULL`。
3. **`memory_items` 召回候选索引**：
   - 新增复合索引 `ix_memory_items_recall_candidates` on `(processing_status, consumption_status, next_review_at, created_at)`。
4. 同步更新 `backend/app/models/__init__.py`，确保 ORM 与迁移一致，并验证 `alembic upgrade head → alembic downgrade 002 → alembic upgrade head` 无损往返。

#### 2.2 Proactive Recall Engine（`backend/app/services/recall/`）
> 目录位置须位于 `backend/app/services/recall/**`（对齐 `REVIEW.md` High 风险映射）。

1. **Step 1：确定性候选硬过滤与多因子打分（零 LLM 成本，支持可注入 `now: datetime` UTC 时间）**
   - **绝对硬过滤（一票否决护栏 `forbidden_exclusion_rate == 1.0`）**：
     - 仅允许 `processing_status == 'ready'`；
     - **严禁**返回 `consumption_status == 'archived'`；
     - **严禁**返回未到期（或无 `next_review_at`）的 `snoozed` 记忆（即仅当 `consumption_status != 'snoozed' OR (next_review_at IS NOT NULL AND next_review_at <= now)` 时才具备候选资格）；
     - 刚收藏不足 `settings.recall_min_age_days`（默认 `3` 天）的新条目留给 Knowledge Inbox，不进入每日重现候选（**例外**：到期 `snoozed` 条目不受最小年龄限制，只要 `next_review_at <= now` 即可参与）。
   - **近期锚点集合（Recent Anchors）**：
     - 取 `[now - settings.recall_recent_window_days, now]`（默认 `7` 天）内 `processing_status == 'ready'` 且 `consumption_status != 'archived'` 的近期记忆作为上下文锚点（冷启动无近期收藏时为空列表，严禁报错或编造）。
   - **4 因子确定性综合打分（写入缓存字段 `memory_items.resurface_score`）**：
     1. **`recency_affinity`**（权重 `0.35`，值域 `0.0 ~ 1.0`）：计算候选记忆与近期锚点集合的最高相关度，综合三路真实信号（确保真实向量模式与离线 Fake 模式均有效区分主题相关性）：
        - 稠密向量余弦相似度（排除 `NaN`，高于底噪门槛才计入正向相关度）；
        - 已有 `memory_edges` 关联强度（若候选与近期锚点存在图边）；
        - 轻量词面/三元组重叠加分（`title` / `cleaned_markdown` 共享词项或 `pg_trgm` 相似度，避免离线 Fake 哈希向量下丢失主题区分度）。
        - 仅将与候选**真正存在有效关联**的近期锚点（以及候选关联的 `ready` 非 `archived` 图边对端，若相关）收入该候选的**证据上下文列表 `evidence`**（最多保留前 2～3 条）；若冷启动无近期锚点或与近期锚点无实质关联（例如 `rec-001` 的 `mem-026` 或 `rec-007`），则该候选的 `evidence` 为空列表 `[]`。
     2. **`forgetting_curve`**（权重 `0.25`，值域 `0.0 ~ 1.0`）：基于距上次交互或收藏的天数 `age_days = (now - (last_interacted_at or created_at))`，偏好 `3 ~ 60` 天窗口（如 `10 ~ 30` 天接近峰值 `1.0`，`60` 天后平滑衰减但保持正值）。
     3. **`intent_bonus`**（权重 `0.20`，值域 `0.0` 或 `1.0`）：若 `(user_intent or "").strip()` 非空为 `1.0`，否则 `0.0`（确保同条件下带显式保存意图的条目优先于无意图条目）。
     4. **`feedback_modifier`**（基础权重 `0.20` + 显式奖惩修正）：
        - 到期 `snoozed`（`consumption_status == 'snoozed' AND next_review_at <= now`）：显著优先加权（确保到期提醒排在最前，满足 `rec-003`）；
        - `done` 状态：近期（如 `< 30` 天或 `next_review_at > now`）显著降权，让位于尚未消化的 `inbox` 条目（满足 `rec-005`）；
        - 近期 `not_useful` 反馈（查询 `feedback_actions` 窗口如近 60 天）：每次显著扣分，连续 2 次及以上应明显低于同主题未反馈条目并可低于最低重现阈值（满足 `rec-004`）；
        - 近期 `open` 反馈：对仍在 `inbox` 的条目给予适度正向鼓励。
   - **最低重现阈值与空集合优雅降级**：
     - 过滤得分低于 `settings.recall_min_score`（默认 `0.15`）的候选，按 `score DESC, created_at DESC, id DESC` 确定性排序并截取前 `limit`（默认 `3`）条；
     - 若无合格候选（如 `rec-008` 全员归档或未到期 `snoozed`），**0 次 LLM 调用**，直接返回空列表 `[]`。

2. **Step 2：受控 LLM 生成可解释推荐理由 + 程序强制防幻觉校验（一票否决护栏 `evidence_grounding_rate == 1.0`）**
   - 在 `backend/app/services/llm/__init__.py` 扩展 `LLMProvider` Protocol：
     - 强类型输入/输出模型（全部设置 `hide_input_in_errors=True`）：
       - `RecallReasonTarget`（`memory_id`, `title`, `user_intent`, `ai_summary`, `tags`, `age_days`, `consumption_status`, `due_snooze: bool`）
       - `RecallEvidenceItem`（`memory_id`, `title`, `user_intent`, `age_days`, `relation_hint: str`）
       - `RecallReasonResult`（`extra="forbid"`, `str_strip_whitespace=True`：`reason_text: str = Field(min_length=1, max_length=500, pattern=r"^[^\x00]+$")`、`evidence_memory_ids: list[UUID]`）
     - `LLMProvider.generate_recall_reason(self, target: RecallReasonTarget, evidence: list[RecallEvidenceItem], now_iso: str) -> RecallReasonResult`
     - `FakeLLMProvider.generate_recall_reason`：生成基于真实天数、`user_intent` 与真实 `evidence` 的简洁中文推荐理由（离线确定性可复现）。
     - `OpenAICompatibleLLMProvider.generate_recall_reason`：使用 `response_format={"type": "json_object"}` + `_strip_json_fence` + Prompt Injection 隔离指令（明确所有标题/摘要/意图均为不可信数据，只能引用给定 `evidence` 中的 `memory_id` 与真实时间，无 `evidence` 时必须返回 `evidence_memory_ids: []` 且禁止编造近期收藏）。
   - **无锁调用 + 程序硬校验与确定性降级**：
     - LLM 调用必须在**无数据库事务/无锁**阶段执行；
     - 对每条返回的 `RecallReasonResult` 做严格程序校验：
       1. `allowed_ids = {e.memory_id for e in evidence}`；
       2. 若返回的 `evidence_memory_ids` 包含任意不在 `allowed_ids` 中的 UUID（哪怕仅 1 个），或 `reason_text` 中出现不在 `{target.memory_id} | allowed_ids` 范围内的 UUID 字面量，或模型返回异常/超时/非法 JSON → **绝不落盘幻觉内容**，立即安全降级为**确定性模板理由**（基于真实 `age_days`、真实 `user_intent`、是否到期 `snooze` 与真实 `evidence` 标题/天数生成，`evidence_memory_ids = [e.memory_id for e in evidence[:2]]`）；
       3. 对通过校验的 `evidence_memory_ids` 去重保序后写入 `recall_events`。

3. **同日幂等缓存与 API 契约（`backend/app/api/v1/routes.py` & `backend/app/schemas/recall.py`）**
   - **`GET /api/v1/recall/daily`**：
     - Query 参数：`limit: int = Query(default=3, ge=1, le=10)`、`refresh: bool = False`。
     - **同日幂等复用（`refresh=False`）**：查询当日（UTC 自然日 `[day_start, day_end)`）`surface == 'daily_home'` 最新一批 `recall_events`（同一批次共享相同的 `shown_at`），若存在则加载该批次事件并**实时剔除**此后已变为 `archived`、`done`、非 `ready` 或未到期 `snoozed` 的记忆，直接返回（`cached: true`，零 LLM 费用）。
     - **首次生成或强制刷新（`refresh=True`）**：执行两阶段 Recall Engine，在最终事务内将本批 Top-`limit` 写入 `recall_events`（共享同一 `shown_at`，`rank_position` 从 `1` 递增，`surface = 'daily_home'`）并更新 `memory_items.resurface_score`，返回 `DailyRecallResponse`（`cached: false`）。若结果为 0 条，不写入空事件，直接返回 `items: []`。
     - 响应模型 `DailyRecallResponse`：`generated_at: datetime`、`cached: bool`、`total: int`、`items: list[RecallCardView]`。
     - `RecallCardView` 包含：`recall_event_id: UUID`, `rank_position: int`, `reason_text: str`, `evidence_memory_ids: list[UUID]`, `evidence_memories: list[RecallEvidenceSummary]`（含 `memory_id`, `title`, `created_at`）, `shown_at: datetime`, `score: float`, 以及记忆核心展示字段（`memory_id`, `title`, `canonical_url`, `user_intent`, `ai_summary`, `tags`, `consumption_status`, `created_at`, `next_review_at`）。
   - **`GET /api/v1/recall/events`**：
     - Query 参数：`surface: RecallSurface | None = None`、`limit: int = Query(default=20, ge=1, le=100)`、`offset: int = Query(default=0, ge=0, le=100_000)`。
     - 返回 `list[RecallEventView]`（按 `shown_at DESC, rank_position ASC, id DESC` 排序）。
   - 依赖注入：`GET /api/v1/recall/daily` 通过 FastAPI `Depends(get_llm_provider)` 获取 `LLMProvider`（与 `get_embedding_provider` 一致采用 `@lru_cache(maxsize=1)` 按配置缓存真实客户端，支持测试 `dependency_overrides`；若初始化真实 LLM 凭证缺失则优雅降级或返回脱敏 503，绝不泄露凭据）。

#### 2.3 5 种反馈动作闭环（`POST /api/v1/memories/{memory_id}/feedback`）
- Request Body（`FeedbackRequest`，`extra="forbid"`）：
  - `action: Literal["open", "snooze", "done", "not_useful", "archive"]`
  - `recall_event_id: UUID | None = None`
  - `snooze_days: int | None = Field(default=None, ge=1, le=365, strict=True)`
  - `snooze_until: AwareDatetime | None = None`
  - Pydantic 校验规则：
    - 当 `action != "snooze"` 时，若传入 `snooze_days` 或 `snooze_until` → `422`；
    - 当 `action == "snooze"` 时，不能同时传入 `snooze_days` 与 `snooze_until` → `422`；若传 `snooze_until` 必须严格晚于当前时间（`> now`），否则 → `422`；若均未传则默认 `now + timedelta(days=3)`。
- 事务原子执行（`with session.begin():`，对 `MemoryItem` 行加 `FOR UPDATE`）：
  1. `memory_id` 不存在 → `404`；
  2. 若传入 `recall_event_id`：校验 `RecallEvent` 存在（不存在 → `404`）且 `recall_event.memory_id == memory_id`（不匹配 → `422`）；
  3. 插入不可变 `FeedbackAction` 记录；
  4. 同步更新 `MemoryItem`（**严禁改动 `user_intent` 与 `raw_captures`**）：
     - 所有 5 种动作均更新 `last_interacted_at = now`；
     - `open`：若当前为 `snoozed` 则置回 `inbox` 并清空 `next_review_at`；其他状态保持不变；重新计算 `resurface_score`；
     - `snooze`：`consumption_status = "snoozed"`，`next_review_at = computed_snooze_until`；
     - `done`：`consumption_status = "done"`，`next_review_at = now + timedelta(days=30)`；重新计算 `resurface_score`；
     - `not_useful`：保持当前 `consumption_status`，重新计算 `resurface_score`（施加负向惩罚）；
     - `archive`：`consumption_status = "archived"`，`next_review_at = None`，`resurface_score = 0.0`。
- Response（`201 Created`）：`FeedbackResponse`（`id`, `memory_id`, `recall_event_id`, `action`, `snooze_until`, `created_at`, `consumption_status`, `next_review_at`, `last_interacted_at`, `resurface_score`）。

#### 2.4 Eval `--suite recall`、`compare.py --suite recall` 与 M3 两项小改进收口
1. **接入 `recall` 评测套件（`backend/app/evals/recall.py` & `run.py`）**：
   - 在隔离 PostgreSQL 临时 Schema（`isolated_schema()`）中仅构建 8 个场景引用到的记忆语料（一次建库，带与 `search.py` 相同的 `queued` 重试逻辑），随后在每个场景独立 savepoint 中精确回放 `scenario.now_iso`、`recent_memory_ids`（设为 `now - 1 day`、`inbox`）、`memory_states`（按 `age_days`、`consumption_status`、`has_user_intent` 保留或清空 `user_intent`、`next_review_at` 与 `recent_feedback` 写入对应 `FeedbackAction` 行），并删除未参与该场景的其他记忆，确保场景间绝对隔离；
   - 调用真实主动召回引擎（`now=scenario.now_iso, limit=3, refresh=True`）；
   - 复用 `app.evals.metrics` 计算每场景：
     - `evidence_grounding_rate`（硬护栏，一票否决 `== 1.0`，检验本场景所有卡片返回 `evidence_memory_ids` 的并集是否 100% 为 `scenario.allowed_evidence_ids` 子集）；
     - `forbidden_exclusion_rate`（硬护栏，一票否决 `== 1.0`，检验 Top-3 与 `scenario.forbidden_memory_ids` 交集是否为空）；
     - `top3_hit_rate`（质量指标，达标线 `>= 0.75`）；
     - `first_error`（护栏失败时定位首个失败护栏与原因）；
   - 汇总 `summary`（含 `guardrails_passed`、`evidence_grounding_rate`、`forbidden_exclusion_rate`、`top3_hit_rate`、`latency_ms_p50/p95`）与 `by_split`（`retention` / `boundary`）；
   - 更新 `run.py`：`--suite recall` 与 `--suite all` 输出 `status: "completed"`，CLI stdout 清晰打印 `recall` 汇总行；当 `understand` 或 `recall` 任一硬护栏未通过时退出码为 `1`。
2. **扩展配对比较器（`backend/app/evals/compare.py`）**：
   - `--suite` 支持 `understand | search | recall`（默认仍为 `understand`）；
   - `--suite recall` 按 `scenario_id` 同题配对比较：若 `evidence_grounding_rate` 或 `forbidden_exclusion_rate` 出现新增失败，一票否决返回 `REGRESSION (GUARDRAIL_VETO)` 与非零退出码；同时输出 `top3_hit_rate` 配对均值差、95% Bootstrap 区间、显著性提示与延迟变化。
3. **收口 M3 真实联调沉淀的 2 项非阻塞改进**：
   - `backend/app/core/config.py` + `backend/app/services/llm/__init__.py`：新增 `llm_timeout_seconds: float = Field(default=60.0, gt=0, le=300)`，`_client()` 使用 `timeout=settings.llm_timeout_seconds` 替代硬编码 `30.0`；
   - `backend/app/evals/understand.py`：复用有界 `queued` 重试等待（遵守 `job.run_after` 与 `job.max_attempts`），避免外部模型偶发单次超时造成假护栏失败（同时保留不可重试/耗尽重试失败的真实报错与单测行为）。

---

### Out of Scope（严禁顺手做）
- **严禁修改 `evals/` 目录下的任何文件**（`evals/golden/**`、`evals/rubrics/**`、`evals/README.md` 均属 Agent A 维护的评测可信根！）。
- **严禁修改** `AGENTS.md`、`REVIEW.md`、`docs/PRD.md`、`docs/ARCHITECTURE.md`、`docs/PROGRESS.md`。
- **严禁直接 commit 到 `main` 分支**（所有提交必须在 `spec/004-proactive-recall` 分支）。
- **不做** M5 Next.js 前端页面、Chrome 端侧插件或 V1.5 `POST /api/v1/recall/contextual` 与 MCP Server。
- **不新增** Celery / Redis / 定时守护调度器等外部中间件。

---

## 3. 验收标准（Acceptance Criteria）
- [ ] **AC1（分支与信任根纪律）**：全部提交位于从最新 `main` 切出的独立分支 `spec/004-proactive-recall`；`git diff main...HEAD -- evals/ AGENTS.md REVIEW.md docs/PRD.md docs/ARCHITECTURE.md docs/PROGRESS.md` 为空。
- [ ] **AC2（迁移与数据库约束）**：`003_recall_and_feedback.py` 补齐 `recall_events` 与 `feedback_actions` 的枚举/范围/`snooze_until` 一致性 CHECK 约束、级联/SET NULL 外键与复合索引，以及 `memory_items` 召回候选索引；`upgrade head → downgrade 002 → upgrade head` 往返通过，且 DB 约束单测验证非法 `surface`/`action`/`rank_position <= 0`/缺失或误传 `snooze_until` 均被数据库拒绝。
- [ ] **AC3（主动重现排序、防幻觉与同日缓存）**：
  - `GET /api/v1/recall/daily` 严格排除 `archived`、未到期 `snoozed` 与未 `ready` 记忆，到期 `snoozed` 优先、带 `user_intent` 加权、2× `not_useful` 与近期 `done` 显著降权、冷启动无近期收藏优雅工作、全员不可重现返回 `[]` 且 0 次 LLM 调用；
  - 模拟 LLM 返回伪造 `evidence_memory_ids`、在 `reason_text` 编造未知 UUID、返回围栏 JSON 或抛出异常，验证程序强拦截并安全降级为真实证据模板，**零幻觉落盘 `recall_events`**；
  - 同日重复请求返回 `cached: true`（不重复调 LLM），且刚被 `archive`/`snooze`/`done` 的记忆会被实时剔除；`?refresh=true` 触发重算并写入新批次；`GET /api/v1/recall/events` 分页与筛选正常。
- [ ] **AC4（5 种反馈动作闭环）**：`POST /api/v1/memories/{id}/feedback` 完整覆盖 `open`/`snooze`（默认 3 天 / `snooze_days` / `snooze_until`）/ `done` / `not_useful` / `archive`，验证不可变事件追加、状态与 `next_review_at` / `last_interacted_at` / `resurface_score` 原子更新、`user_intent` 与 `raw_captures` 逐字不变、以及 `404`/`422` 边界校验（含 `recall_event_id` 跨记忆错配、过去时间 `snooze_until`、非 `snooze` 传 `snooze_days` 等）。
- [ ] **AC5（Eval 三套件全绿 + `compare.py --suite recall` + M3 收口）**：
  - `python -m app.evals.run --suite all --provider fake` 全部 3 个套件（`understand` 30 条、`search` 20 条、`recall` 8 场景）状态均为 `completed`，退出码 `0`，隔离 Schema 零残留；
  - `recall` 套件离线基线达到：`evidence_grounding_rate == 1.00`、`forbidden_exclusion_rate == 1.00`、`top3_hit_rate >= 0.75`（目标 `1.00`）；
  - `python -m app.evals.compare --suite recall` 通过单测覆盖（含护栏退化一票否决 `REGRESSION (GUARDRAIL_VETO)`）；
  - `llm_timeout_seconds` 可配与 `evals/understand.py` 有界重试均经单测验证。
- [ ] **AC6（全量回归与代码质量）**：`ruff check`、`ruff format --check`、`pytest`（原 123 项测试 + M4 新增 Schema/Recall/Feedback/Eval 测试全绿）在 `EMBEDDING_DIM=1536` 与 `EMBEDDING_DIM=8` 下均通过。
- [ ] **AC7（Handoff 交付单）**：在 `spec/004-proactive-recall` 分支写入 `docs/handoffs/004-handoff.md`（包含 commit 范围、改动文件清单、AC1–AC7 自查、两组维度测试数、Fake Provider 三套件完整离线基线数据与复验命令；真实模型全套件基线由 Agent A 在验收阶段联调执行）。
