# Spec 003: 混合检索（RRF）与 Memory Graph 自动关联

- **所属里程碑**: M3（混合检索与记忆关联图）
- **Git 分支（铁律）**: 必须从最新 `main` 切出独立分支 **`spec/003-hybrid-search-and-graph`** 开发与提交，**严禁直接 commit 到 `main`**
- **风险等级**: **High**（涉及新 Alembic 迁移、pgvector HNSW / `pg_trgm` 索引、LLM Prompt 与防幻觉写边、Worker 多任务并发调度 → 验收走 `Deep` 3 视角并行审查 + 核实去噪）
- **状态**: Done（Round 2/3 Deep 审查通过 + 真实模型联调验通，已合入 `main` 并打标签 `v0.3.0-spec003`）
- **前置必读**: [AGENTS.md](../../AGENTS.md)、[REVIEW.md](../../REVIEW.md)、[docs/DEV_FRAMEWORK.md](../DEV_FRAMEWORK.md)、[docs/ARCHITECTURE.md](../ARCHITECTURE.md)、[evals/README.md](../../evals/README.md)

---

## 1. 目标与用户价值
解决“存得进去但找不出来、孤岛收藏之间缺乏联系”的两大核心痛点：
1. **混合语义检索（`POST /api/v1/search`）**：打通「稠密向量检索（`pgvector`）+ 中文/关键词稀疏检索（`pg_trgm` + `tsvector`）+ RRF（`k=60`）融合」，结合上下文感知索引与前置相关性阈值，让用户既能用模糊自然语言找回历史记忆，又能精确命中英文术语/代码标识符与保存意图，同时对库中不存在的无关查询做到干净拒识（零高分误报）。
2. **轻量 Memory Graph 自动关联（`job_type="link"`）**：在记忆理解完成后后台异步发现与历史记忆的强关联，通过「向量 Top-K 候选初筛 → 轻量 LLM 判定 → 程序防幻觉校验」写入 `memory_edges`，为 M4 主动召回与详情页上下文推荐奠定图谱基础。
3. **Eval 闭环接入与技术债收口**：将真实混合检索接入 `backend/app/evals/run.py --suite search`，扩展 `compare.py` 支持 `search` 套件同题配对比较，并收口 Spec 002 遗留的 3 项非阻塞 Minor。

---

## 2. 范围边界

### In Scope（本次必须完成）

#### 2.1 新 Alembic 迁移（`backend/alembic/versions/002_search_and_graph.py`）与模型同步
1. **中文稀疏检索扩展与索引**：
   - 执行 `CREATE EXTENSION IF NOT EXISTS pg_trgm SCHEMA public;`（`downgrade()` 不卸载数据库级扩展，与 `001` 的 `vector` 保持一致）。
   - 在 `memory_chunks` 上创建 `ix_memory_chunks_chunk_text_trgm`：`GIN (chunk_text gin_trgm_ops)`。
   - 在 `memory_items` 上创建 `pg_trgm` GIN 索引覆盖元数据稀疏检索字段：`title`（`ix_memory_items_title_trgm`）、`user_intent`（`ix_memory_items_intent_trgm`）、`ai_summary`（`ix_memory_items_summary_trgm`）。
2. **向量 HNSW 索引与 2000 维上限治理**：
   - `pgvector` 标准 `vector` 列的 HNSW 索引上限为 2000 维。迁移 `002` 在 `settings.embedding_dim <= 2000` 时创建 `ix_memory_chunks_embedding_hnsw`（`USING hnsw (embedding vector_cosine_ops)`）；若 `settings.embedding_dim > 2000`，跳过 HNSW 索引创建并输出明确 warning 日志（`downgrade()` 使用 `DROP INDEX IF EXISTS` 安全回滚）。
   - **运行期维度一致性校验**：在数据库/Worker 层提供 `verify_embedding_dim(conn_or_session)`，查询 `pg_attribute` 校验 `memory_chunks.embedding` 列定义维度（`atttypmod`）与 `settings.embedding_dim` 一致，不匹配时立即抛出明确 `RuntimeError`（错误信息严禁包含连接串或凭据），并在 `ingestion_worker.main()` 启动时调用。
3. **任务队列多类型调度索引与幂等防重约束（`ingestion_jobs`）**：
   - 删除旧 `ix_jobs_due`，重建为 `ix_jobs_due` on `(job_type, status, run_after, created_at)`。
   - 增加 CHECK 约束：`job_type IN ('understand', 'embed', 'link')`。
   - 增加部分唯一索引 `uq_jobs_active_per_memory_type`：`UNIQUE (memory_id, job_type) WHERE status IN ('queued', 'running')`，从数据库层保证同一记忆的同类型活动任务绝对幂等防重。
4. **`memory_edges` 数据一致性硬约束**：
   - 增加 CHECK 约束：`source_memory_id <> target_memory_id`（严禁自环）。
   - 增加 CHECK 约束：`relation_type IN ('related_topic', 'same_project', 'follow_up', 'contradicts')`。
   - 增加规范化无向唯一索引 `uq_memory_edges_pair`：`UNIQUE (LEAST(source_memory_id, target_memory_id), GREATEST(source_memory_id, target_memory_id))`，防止 `(A, B)` 与 `(B, A)` 产生双向重复边，同时保留 `source_memory_id -> target_memory_id` 的语义方向。
   - 将 `memory_edges.source_memory_id` 与 `target_memory_id` 的外键升级为 `ON DELETE CASCADE`。
5. 同步更新 `backend/app/models/__init__.py`，使 ORM 元数据与迁移 `002` 一致，并验证 `alembic upgrade head` → `alembic downgrade 001` → `alembic upgrade head` 可无损往返。

#### 2.2 上下文感知向量索引与混合检索服务（`backend/app/services/search.py` + `POST /api/v1/search`）
1. **上下文感知嵌入输入（Contextual Embedding）**：
   - 在 `understand` 管线生成 `memory_chunks` 向量时，**严格保持 `MemoryChunk.chunk_text` 为纯净清洗正文块**（严禁修改 `chunk_text` 内容，保持 M1 契约与原文片段展示纯净）；
   - 生成向量输入时构造带上下文前缀的文本（包含 `title`、`user_intent`（若非空）、`tags` 与当前 `chunk_text`，且受控截断避免超长），让 `title` / `user_intent` / `tags` 语义自然融入稠密向量空间。
   - 严禁覆写或修改 `memory_items.user_intent` 与 `raw_captures`。
2. **双路召回 + 前置阈值 + RRF 融合**：
   - **检索范围**：仅检索 `memory_items.processing_status == 'ready'` 的记忆；默认包含所有 `consumption_status`（含 `archived`，与 PRD 一致），支持按 `consumption_status` 列表与 `tags` 列表可选过滤。
   - **路 1：Dense 向量路**：
     - 对 `query` 调用 `EmbeddingProvider.embed_texts([query])` 生成查询向量；
     - 在 `memory_chunks` 上按 cosine 相似度 `1 - (embedding <=> query_vec)` 召回候选块，按 `memory_id` 聚合取最高分块；
     - **前置相关性阈值**：仅保留 `dense_score >= settings.search_min_dense_similarity`（默认 `0.30`，可通过 `Settings` 配置）的候选，取前 `candidate_k`（默认 `max(limit * 4, 20)`）进入 RRF。
   - **路 2：Sparse 稀疏路（中文 + 英文/代码双保险）**：
     - 结合 PostgreSQL `tsvector`（`plainto_tsquery('simple', query)` 精确命中英文术语、数字与代码标识符）与 `pg_trgm`（`word_similarity` / 词项切分匹配中文词组与模糊表达），覆盖 `memory_chunks.chunk_text` 以及 `memory_items` 的 `title` / `user_intent` / `tags` / `ai_summary`；
     - 按 `memory_id` 聚合取最佳匹配分与最佳命中片段（优先返回命中的 `chunk_text` 片段；若仅命中标题/意图/摘要则返回对应可读片段）；
     - **前置相关性阈值**：仅保留 `sparse_score >= settings.search_min_sparse_score`（默认 `0.15`，可通过 `Settings` 配置）的候选，取前 `candidate_k` 进入 RRF。
   - **RRF 融合排序**：
     - 仅对至少通过一路前置阈值的候选执行 RRF 融合：
       `rrf_score = (1 / (k + rank_dense) if in_dense else 0) + (1 / (k + rank_sparse) if in_sparse else 0)`，默认 `k = 60`（可通过 `settings.search_rrf_k` 配置）；
     - 按 `rrf_score DESC, memory_items.created_at DESC, memory_items.id DESC` 确定性排序并截断至 `limit`；
     - 若两路均无达标候选（例如无关负查询），直接返回空列表 `[]`（不得强行凑数返回低分结果）。
3. **REST API 契约（`backend/app/api/v1/routes.py` & `backend/app/schemas/search.py`）**：
   - **`POST /api/v1/search`**：
     - Request Body（Pydantic 强校验，拒绝 NUL 字符与纯空白 `query`）：
       - `query: str`（必填，去首尾空白后非空，最大长度 `500`）
       - `limit: int = 10`（`1 <= limit <= 50`）
       - `consumption_status: list[Consumption] | None = None`
       - `tags: list[str] | None = None`
     - Response Body（`200 OK`）：
       - `query: str`
       - `total: int`
       - `items: list[SearchHit]`，每条 `SearchHit` 必须包含：
         - `memory_id: UUID`, `title: str`, `canonical_url: str | None`, `user_intent: str | None`, `ai_summary: str | None`, `tags: list[str]`, `consumption_status: Consumption`, `created_at: datetime`
         - `score: float`（RRF 融合分）, `dense_score: float | None`, `sparse_score: float | None`, `match_sources: list[Literal["dense", "sparse"]]`
         - `matched_snippet: str`（截取自命中的正文块或元数据，≤ 300 字符）, `matched_chunk_index: int | None`
         - `related_memories: list[RelatedMemoryView]`（最多附带前 3 条强关联边摘要，按 `strength DESC` 排序）
   - 依赖注入规范：`POST /api/v1/search` 通过 FastAPI `Depends` 获取 `EmbeddingProvider`（默认按 `settings.use_fake_providers` 返回 `FakeEmbeddingProvider` 或 `OpenAICompatibleEmbeddingProvider`，方便测试 override 且绝不泄露凭据或隐私错误细节；外部 Embedding 异常返回脱敏 `503`）。

#### 2.3 Memory Graph 自动关联管线（`job_type="link"` + `backend/app/services/graph.py`）
1. **`LLMProvider` 扩展（`backend/app/services/llm/__init__.py`）**：
   - 定义强类型结构：`LinkMemoryContext`、`LinkCandidate`、`ProposedEdge`（`target_memory_id: UUID`, `relation_type: Literal["related_topic", "same_project", "follow_up", "contradicts"]`, `strength: FiniteFloat` in `[0, 1]`, `reason: str` 非空）、`LinkResult`（`edges: list[ProposedEdge]`）。
   - 在 `LLMProvider` Protocol 中新增 `link_memories(self, source: LinkMemoryContext, candidates: list[LinkCandidate]) -> LinkResult`。
   - `FakeLLMProvider.link_memories`：提供确定性离线实现（例如基于共享 tags / 候选相似度生成可复现关联边，便于端到端单测验证完整写边闭环）。
   - `OpenAICompatibleLLMProvider.link_memories`：使用受控 `response_format={"type": "json_object"}` + Prompt Injection 隔离指令（明确所有记忆正文与意图均为不可信数据，且只能在给定 `candidates` 的 `memory_id` 中选择），严格解析校验。
2. **自动入队与隔离容错**：
   - 在 `ingestion_worker.py` 中，当 `understand` 任务成功提交并置 `memory.processing_status = "ready"` 时，在**同一最终事务**内幂等入队一条 `job_type="link"` 任务（若已存在该记忆的 `queued`/`running` `link` 任务则跳过）。
   - **`link` 任务独立性**：`link` 任务的执行、重试或最终失败**绝对不得**回退或修改 `memory_items.processing_status`（记忆保持 `"ready"` 可正常浏览和搜索），也不得触碰 `user_intent` 或 `raw_captures`。
   - `capture.latest_job(session, memory_id, job_type: str | None = "understand")` 默认按 `job_type="understand"` 查询，确保 `POST /api/v1/captures` 去重与 `GET /api/v1/memories/{memory_id}` 的 `ingestion_job` 字段向后兼容 M1。
3. **两阶段无锁关联执行**：
   - `process_next_job(session, llm_provider, embedding_provider, *, job_type: str | None = None)` 支持按指定 `job_type` 领取，或 `job_type=None` 时同时消费 `understand` 与 `link`（优先消费 `understand`，复用完全相同的 3 阶段无锁 + 5 分钟租约 Fencing + 指数退避 + 最多 3 次重试 + 脱敏错误日志机制）。
   - **Stage 1（确定性向量候选初筛，无 LLM 调用）**：
     - 读取源记忆 `memory_chunks` 的向量，计算源记忆均值向量（或各块最大 cosine 相似度），在 `memory_chunks` 中查找 `memory_id != source_id` 且 `memory_items.processing_status == 'ready'` 且相似度 `>= settings.link_min_candidate_similarity`（默认 `0.35`）的 Top-K 候选（默认 `K = 8`）；
     - 若无达标候选，不调用 LLM，直接标记 `link` 任务 `succeeded`。
   - **Stage 2（LLM 判定 + 程序防幻觉校验 + 幂等落库）**：
     - 在**无事务/无锁**阶段调用 `llm_provider.link_memories(...)`；
     - **程序强制防幻觉校验**：
       1. 丢弃所有 `target_memory_id` 不在候选 ID 集合中、或等于 `source_memory_id` 的边；
       2. 过滤 `strength < settings.link_min_strength`（默认 `0.5`）的弱边；
       3. 按 `strength DESC` 去重并截断最多 `settings.link_max_edges`（默认 `5`）条；
     - 在重新校验租约归属后的最终事务内，按 `(LEAST(source, target), GREATEST(source, target))` 幂等 upsert 写入 `memory_edges`。
4. **关联图查询 API**：
   - `GET /api/v1/memories/{memory_id}` 响应 `MemoryDetail` 新增 `related_memories: list[RelatedMemoryView]`（按 `strength DESC, created_at DESC` 排序，查询 `source_memory_id == id OR target_memory_id == id` 并返回对端记忆信息与关联方向 `outgoing` / `incoming`）。
   - 新增 `GET /api/v1/memories/{memory_id}/edges`（返回该记忆的 `list[RelatedMemoryView]`，不存在时返回 `404`）。

#### 2.4 Eval 套件接入（`--suite search` + `compare.py` 扩展 + Spec 002 3 项 Minor 收口）
1. **接入 `search` 评测套件（`backend/app/evals/search.py` & `run.py`）**：
   - 在隔离 PostgreSQL 临时 Schema 中运行 `alembic upgrade head`，导入 `evals/golden/memories.jsonl` 全部 30 条记忆并执行 `understand` 管线建库（确保检索语料库完整，即使指定 `--limit N` 也只截取前 N 条查询，不缩减 30 条记忆库）；
   - 依次对 `evals/golden/search_queries.jsonl` 20 条查询调用真实混合检索服务（`limit=5`）；
   - 复用 `backend/app/evals/metrics.py` 的 `recall_at_k`、`mrr_at_k`、`negative_rejection_rate` 逐条记录 `cases`（含 `query_id`, `query_type`, `split`, `expected_memory_ids`, `returned_memory_ids`, `top_score`, `latency_ms` 与对应指标），并输出 `summary`、`by_split`、`by_query_type`；
   - `python -m app.evals.run --suite search --provider fake|openai` 与 `--suite all` 输出 `status: "completed"`（`recall` 仍为 `not_implemented`）；CLI stdout 汇总表清晰打印 `search` 的 `Recall@5`、`MRR@5`、`NegRej`、`p50/p95`。
2. **扩展配对比较器（`backend/app/evals/compare.py`）**：
   - 新增 `--suite understand|search` 参数（默认 `understand`，100% 兼容 M2 用法）；
   - `--suite search` 时校验 `dataset_sha256` 并按 `query_id` 同题配对比较 `recall_at_5`（正样本）、`mrr_at_5`（正样本）、`negative_rejection_rate`（负样本）与 `p50/p95` 延迟，输出 `improved_queries`、`regressed_queries`、`unchanged_queries`、95% Bootstrap 区间与显著性提示。
3. **顺手收口 `PROGRESS.md` §6.2 遗留的 3 项 Minor**：
   - **Minor 1**：临时 Schema 清理逻辑（`understand.py` 与 `search.py` 共享）在 `finally:` 中执行 `DropSchema` 前先判断 `if not conn.invalidated:` 并先 `conn.rollback()`，避免外网/连接中断时 `PendingRollbackError` 掩盖原始异常。
   - **Minor 2**：`backend/app/evals/run.py` 中 `--output` 保护 `evals/` 目录的守卫除字面 `is_relative_to(ROOT)` 外，补充 `os.path.samefile()` 祖先路径检查，彻底堵住 macOS APFS 大小写不敏感文件系统下 `../Evals/...` 绕过。
   - **Minor 3**：`backend/app/evals/loader.py` 改用逐行读取 + `line.rstrip("\r\n")` 替代 `read_text().splitlines()`，避免合法 JSON 字符串中的 `U+2028`/`U+2029` 被误拆行。

---

### Out of Scope（严禁顺手做）
- **严禁修改 `evals/` 目录下的任何文件**（`evals/golden/**`、`evals/rubrics/**`、`evals/README.md` 均属 Agent A 维护的评测可信根！）。
- **严禁修改** `AGENTS.md`、`REVIEW.md`、`docs/PRD.md`、`docs/ARCHITECTURE.md`、`docs/PROGRESS.md`。
- **严禁直接 commit 到 `main` 分支**（所有提交必须在 `spec/003-hybrid-search-and-graph` 分支）。
- **不做** M4 每日主动召回排序（`resurface_score`）、推荐理由生成或 `feedback_actions` 闭环接口。
- **不做** M5 前端 Web 页面、Chrome 插件或 MCP Server。
- **不引入**自定义 Postgres 镜像、重型 GraphRAG 实体抽取框架、或外部付费 Reranker 服务（保持单库 `pgvector/pgvector:pg16` + 零额外中间件）。

---

## 3. 验收标准（Acceptance Criteria）
- [ ] **AC1（分支与信任根纪律）**：全部提交位于从最新 `main` 切出的独立分支 `spec/003-hybrid-search-and-graph`；`git diff main...HEAD -- evals/ AGENTS.md REVIEW.md docs/PRD.md docs/ARCHITECTURE.md docs/PROGRESS.md` 为空。
- [ ] **AC2（迁移与索引完备）**：`002_search_and_graph.py` 正确安装 `pg_trgm`、建立 chunk/item `gin_trgm_ops` 索引、在 `dim <= 2000` 时建立 HNSW 索引（且验证 `dim > 2000` 安全跳过不崩溃）、重建 `ix_jobs_due` 为 `(job_type, status, run_after, created_at)`、补齐 `ingestion_jobs` 活动任务部分唯一索引及 `memory_edges` 防自环/合法类型/规范化无向唯一约束；`upgrade head → downgrade 001 → upgrade head` 往返通过；`verify_embedding_dim` 在维度不匹配时快速报错。
- [ ] **AC3（混合检索契约与边界）**：`POST /api/v1/search` 在单测/集成测试中验证：
  - 中文模糊短语（`pg_trgm`）、英文/代码精确术语（`tsvector`）、语义向量（`pgvector`）、以及 `user_intent` / `title` / `tags` 上下文均可正确命中并返回规范 `SearchHit`（含纯净原文 `matched_snippet`、`user_intent`、分路分数与 `related_memories`）；
  - RRF 融合正确提升双路命中排序；
  - 无关负查询在两路均低于阈值时返回空列表 `[]`；
  - 未完成（`pending`/`failed`）记忆不泄露到搜索结果，可选 `consumption_status` / `tags` 过滤与输入校验（空白查询、NUL 字符、非法 limit）准确生效。
- [ ] **AC4（Memory Graph 自动关联与防幻觉）**：
  - `understand` 完成后同一事务幂等入队 `link` 任务；重跑 `understand` 不会重复入队活动 `link` 任务；
  - `link` 任务复用 3 阶段无锁 + 租约 Fencing；失败重试与最终失败均不影响 `memory.processing_status == "ready"`；
  - 无候选时零 LLM 调用直接 `succeeded`；
  - LLM 返回伪造的 `target_memory_id`（不在候选集）或自环 ID 或弱边时，程序强制拦截丢弃（零幻觉写入 `memory_edges`）；重复运行幂等更新无重复边；
  - `GET /api/v1/memories/{id}` 与 `GET /api/v1/memories/{id}/edges` 正确返回双向可见的关联记忆。
- [ ] **AC5（Eval `search` 套件 + `compare.py` + 3 项 Minor 收口）**：
  - `python -m app.evals.run --suite all --provider fake` 在无外部 API Key 环境下跑通 `understand`（30 条，4 护栏全 `1.00`）与 `search`（20 条，`status == "completed"`，负样本拒识率清晰上报），隔离 Schema 零残留；
  - `python -m app.evals.compare --suite search` 通过单测覆盖；
  - Spec 002 遗留的 3 项 Minor 全部收口并有对应单测验证（`conn.invalidated`、`samefile` 大小写绕过、`U+2028` 换行）。
- [ ] **AC6（全量回归与代码质量）**：`ruff check`、`ruff format --check`、`pytest`（原 84 项测试 + M3 新增 Schema/Search/Graph/Eval 测试全部绿灯）在 `EMBEDDING_DIM=1536` 与 `EMBEDDING_DIM=8` 下均通过。
- [ ] **AC7（Handoff 交付单）**：在 `spec/003-hybrid-search-and-graph` 分支写入 `docs/handoffs/003-handoff.md`（包含 commit 范围、改动文件清单、Fake Provider `understand` + `search` 离线基线结果与复验命令；真实模型 API Key 基线由 Agent A 在验收阶段与人类联调执行）。
