# REVIEW.md — AI Memory Layer 代码审查契约

> 供 Agent A（验收与审查）及 `code-review-playbook` Skill 使用。随着技术栈和目录结构在 Phase 0 确定后，需同步补充具体文件路径。

## 1. 审查原则
- **只抓真缺陷**：逻辑 Bug、回归、安全漏洞、数据一致性风险、违背 Spec 契约。
- **拒绝噪音**：不挑剔 Formatter/Linter 能管的风格问题，不翻旧账抱怨本次 Diff 未改动的历史代码。
- **3 轮上限 & 增量聚焦**：第 2～3 轮只审新增增量 Diff；超过 3 轮停止拉锯，退一步重审 Spec 或架构。
- **责任锚定**：AI 负责高信噪比检出与验证，最终合并与发布由人类拍板负责。

---

## 2. 风险分层与审查深度

| 风险等级 | 具体文件路径与涉及范围 | AI 审查深度 | 验收要求 |
| :--- | :--- | :--- | :--- |
| **High** | `backend/alembic/**`、`backend/app/models/**`（核心 Schema 与迁移）、`backend/app/services/llm/**`（凭证/Prompt/模型抽象）、`backend/app/services/recall/**`（排序与防幻觉理由）、`docker-compose.yml`、CORS/鉴权与隐私隔离、`extension/manifest.json`（浏览器权限边界） | `Deep`（3 视角并行 + 核实去噪） | 必须通过测试 + Eval 无回退 + 人类重点确认 |
| **Medium** | `backend/app/api/**`、`backend/app/services/capture*`、`backend/app/services/search.py`、`backend/app/services/graph.py`、`backend/app/workers/**`、`backend/app/evals/**`、`web/src/**`、`extension/src/**` | `Standard`（2 视角并行 + 核实） | 确认缺陷全部清零 + 测试通过 |
| **Low** | `docs/**`、`README.md`、独立测试补充（`backend/tests/**`）、纯样式与文案调整 | `Quick`（单次聚焦检查） | 基础检查通过即可 |

---

## 3. 本项目专项审查清单

### 端侧采集与解析（Capture & Understand）
- [ ] 是否坚持“端侧提取优先”，没有把易被风控的平台硬塞给脆弱的服务端爬虫？
- [ ] 异步任务具备幂等性、超时控制、失败重试与明确错误状态（不能静默丢数据）。
- [ ] 用户的 `user_intent`（显式保存意图）与 AI 推测字段严格分离，互不覆盖。

### 记忆、检索与主动召回（Memory & Recall Engine）
- [ ] 处理了空检索结果、超长上下文截断、模型返回格式异常等降级情况。
- [ ] 每条主动召回均附带可解释的推荐理由，且关联引用指向真实存在的记忆 ID（防幻觉）。
- [ ] 修改 Prompt、切分策略或召回排序逻辑时，已同步更新或重跑 `evals/` 基准测试。

### 隐私、安全与越权防线
- [ ] 无 API Key、用户私密笔记或 Cookie/Token 以明文写入日志或前端打包产物。
- [ ] Agent B 未擅自改动 `PRD.md`、`ARCHITECTURE.md`、`REVIEW.md` 或 `evals/` 基准。

---

## 4. 明确不审查项（Non-Goals）
- 代码格式化、import 排序（交给 Linter/Formatter）。
- 无实际缺陷的主观命名偏好。
- 本次 Diff 之外的历史技术债。
