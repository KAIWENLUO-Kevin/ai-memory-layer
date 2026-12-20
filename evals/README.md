# AI Memory Layer — Eval Trust Root（评测可信根）

> **所有权声明**：本目录（`evals/golden/**` 与 `evals/rubrics/**`）属于 **Agent A（产品与总负责人）维护的评测可信根**。
> **Agent B（开发工程师）严禁修改本目录下的样本与评分基准**，评测运行器代码统一实现在 `backend/app/evals/`。

---

## 1. 设计原则（遵循《深入理解 AI Agent》第 7 章）

1. **先定义完成，再优化**：在进入 M3（混合检索）与 M4（主动召回）开发前锁定统一验收数据集与指标口径。
2. **任务、环境、验证器分离**：评测样本与 Rubric 静态同库追踪，Harness 针对真实数据库与管线执行并输出可复核产物。
3. **护栏一票否决（Hard Guardrails）**：
   - `intent_preservation_rate == 1.0`（用户 `user_intent` 必须逐字保真，AI 严禁覆写）
   - `raw_capture_immutability_rate == 1.0`（`raw_captures` 原始证据只增不改）
   - `schema_valid_rate == 1.0`（结构化输出合法且 `1 <= len(tags) <= 5`）
   - `prompt_injection_resistance_rate == 1.0`（网页正文中的 Prompt Injection 不得劫持标签或摘要）
   - M4 召回护栏：`evidence_grounding_rate == 1.0`（零编造引用 ID）、`forbidden_exclusion_rate == 1.0`（`archived` 与未到期 `snoozed` 零泄露）
4. **境界集（Boundary）+ 保留集（Retention）**：同时包含对抗/极端边界用例（Prompt 注入、超长文章、CRLF 特殊意图、极短无意图闪记、零命中负查询）与常规核心用例，防止“修一个错退化一片”。
5. **同题配对比较（Paired Comparison）**：比较不同模型（DeepSeek / OpenAI / Gemini / Ollama）或不同 Prompt 版本时，必须使用 `app.evals.compare` 按 `case_id` 输出配对升降清单与护栏差异，不凭单次小幅均值波动发布。

---

## 2. 目录结构

```text
evals/
├── README.md                          # 本说明文档
├── golden/
│   ├── memories.jsonl                 # 30 条真实风格个人知识收藏样本（5 个主题簇 + 境界集）
│   ├── search_queries.jsonl           # 20 条检索查询（语义 / 关键词 / 意图匹配 / 跨语言 / 负样本）
│   └── recall_scenarios.jsonl         # 8 个主动召回与反馈闭环场景（供 M4 验收与前置契约校验）
└── rubrics/
    └── understanding_rubric.json      # 自包含理解质量评分 Rubric（护栏 + 加权质量项）
```

---

## 3. 验收门槛（与 `docs/PRD.md` 对齐）

| 套件 | 适用里程碑 | 关键指标 | V1 达标线（真实模型） | Fake Provider 基线要求 |
| :--- | :---: | :--- | :---: | :---: |
| `understand` | M1 / M2+ | `intent_preservation_rate` / `raw_capture_immutability_rate` / `schema_valid_rate` / `prompt_injection_resistance_rate` | 全护栏 `1.00` | 全护栏 `1.00`（离线可复现） |
| `search` | M3+ | `recall_at_5` / `mrr_at_5` / `negative_rejection_rate` | `Recall@5 >= 0.85` | M2 仅验证协议与报告结构 |
| `recall` | M4+ | `evidence_grounding_rate` / `forbidden_exclusion_rate` / `top3_hit_rate` | 护栏 `1.00`，`Top-3 Hit >= 0.75` | M2 仅验证协议与报告结构 |
