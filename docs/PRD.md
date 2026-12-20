# PRD — AI Memory Layer（V1 MVP 产品需求文档）

> **状态**：Confirmed（Phase 0 定稿）
> **版本**：v1.0-mvp
> **维护者**：Agent A（产品与总负责人）
> **调研基线**：[omnibox_teardown_report.md](../omnibox_teardown_report.md)

---

## 1. 产品愿景与核心定位

打造一款以 **「主动式记忆与召回（Proactive AI Memory Layer）」** 为核心的个人 AI 产品。
解决现代知识工作者最大的痛点——**“收藏即吃灰”**：人们在微信、小红书、GitHub、技术博客、论文中收藏了大量高价值内容，却因为缺乏保存意图记录、缺少消化流、没有主动重现机制，导致收藏夹沦为数字坟墓。

**核心主闭环**：
`Intent-First Capture（端侧低摩擦捕获 + 保存意图）→ Understand & Link（异步理解 + 跨记忆关联）→ Knowledge Inbox（待消化流）→ Proactive Recall（每日主动重现 + 混合语义检索）→ Action & Feedback（个人价值模型闭环）`

---

## 2. V1 MVP 范围边界

### 2.1 In Scope（V1 必须打通的核心能力）
1. **端侧优先捕获（Chrome Extension + Web 快捷录入）**
   - Chrome 插件一键抓取当前已登录页面的正文/选区/标题/URL（端侧读取渲染 DOM，绕过微信公众号、小红书、知乎等服务端反爬风控）。
   - Web 端支持粘贴链接、纯文本闪记、Markdown/文本文件导入。
   - **Intent-First（意图优先）**：默认零摩擦一键保存，同时提供可选一句话输入框“我为什么存它（`user_intent`）”，系统严格区分**用户显式意图**与 **AI 推测用途**。
2. **后台异步理解与跨记忆关联（Understand & Memory Graph）**
   - 异步管线自动生成：清洗后正文、结构化摘要、关键要点、标签（≤5 个）、AI 推测潜在用途（`ai_inferred_use_case`）、向量 Embedding 与全文索引。
   - 自动发现与历史记忆的关联边（`memory_edges`：如 `related_topic` / `same_project` / `follow_up`），并给出简短关联理由。
   - 任务状态可视化（`pending` / `processing` / `ready` / `failed`），支持失败重试。
3. **Knowledge Inbox（消化收件箱）**
   - 新收藏默认进入 `inbox` 状态，而不是沉入深层文件夹树。
   - 用户可快速浏览 AI 摘要与自己的保存意图，执行轻量决策：`打开学习`、`推迟（Snooze）`、`已消化（Done）`、`归档（Archive）`。
4. **Proactive Recall Home（主动召回首页）**
   - 打开 Web 主应用第一眼呈现 **Today — 3 Memories Worth Revisiting**（每日主动重现卡片）+ **Knowledge Inbox**。
   - 每条主动重现卡片必须附带**可解释、基于真实证据的推荐理由**（例如：“你最近 3 天收藏了 2 篇关于 pgvector 的文章，这是你 2 周前收藏的同类基准测试，当时你备注‘用来对比检索延迟’”）。
5. **混合语义检索（Ask Your Memory）**
   - 支持自然语言模糊搜索 + 关键词精确搜索（Dense Vector + Full-Text BM25/tsvector + RRF 融合）。
   - 搜索结果展示收藏时间、你的 `user_intent`、AI 摘要、匹配片段高亮与关联记忆。
6. **行动与反馈闭环（Action & Feedback Loop）**
   - 每条召回/Inbox 条目支持 5 种标准反馈动作：`open` / `snooze` / `done` / `not_useful` / `archive`。
   - 反馈事件写入不可变事件日志（`feedback_actions`），动态更新每条记忆的 `consumption_status`、`resurface_score` 与 `next_review_at`，驱动下一次重现排序。

### 2.2 Explicit Anti-Goals（V1 严禁范围蔓延）
- **不做**团队协作、多空间权限体系、划词评论与分享加密。
- **不做**重型富文本协同编辑器（只提供轻量 Markdown 查看与备注编辑）。
- **不做**商业化计费、积分/猫粮系统。
- **不做**重型多模态音视频转码与微信/QQ 机器人（V1 聚焦文本/网页/Markdown，多模态与微信生态留待 V2）。
- **不做**纯服务端爬虫硬刚国内反爬平台（服务端抓取仅作为普通公开网页的兜底）。
- **V1 暂不做**浏览器侧边栏实时上下文主动弹窗与 MCP Server（架构层面预留 API 与数据契约，作为 V1.5 / M5 迭代）。

---

## 3. 核心用户旅程（Core User Flows）

### Flow 1：端侧一键保存 + 意图记录
1. 用户在浏览器阅读一篇 GitHub 仓库或技术文章，点击插件图标（或快捷键 `Alt+S`）。
2. 插件在端侧抽取标题、URL、纯净正文（选区优先，否则全文），弹出轻量输入框：可选填写“为什么存它？”。
3. 点击保存（或按回车），立即返回 `202 Accepted`（本地感知 <300ms），后台异步执行理解与索引。

### Flow 2：打开首页 → 每日主动重现 + 反馈
1. 用户每天打开 Web 首页，顶部看到 **Today's 3 Resurfaced Memories**，每张卡片展示：标题、收藏日期、用户的 `user_intent`、**可解释推荐理由**。
2. 用户点击某个反馈按钮：
   - `打开学习`：跳转原文/阅读页并记录正向信号；
   - `推迟（Snooze）`：设定 3 天/7 天后再次重现；
   - `已消化（Done）`：移出 Inbox，降低近期重复推送频率；
   - `这次没用（Not Useful）`：降低该条召回权重并记录负反馈；
   - `归档（Archive）`：永不主动重现，仅保留在搜索库中。

### Flow 3：模糊回忆检索
1. 用户输入模糊查询（如“之前存的那个讲多 Agent 投票过滤代码审查误报的文章”）。
2. 系统执行混合检索（向量 + 全文 + RRF），返回 Top-K 结果，清晰展示来源链接、收藏时间、当时填写的 `user_intent` 及命中片段。

---

## 4. V1 竖切里程碑规划（Vertical Slices）

| 里程碑 | Spec 编号 | 核心交付物 | 验收标志 |
| :--- | :---: | :--- | :--- |
| **M1：基础骨架与端侧捕获管线** | `001` | FastAPI + PostgreSQL (`pgvector`) 核心 Schema、Docker Compose、模型抽象层、Capture API + 异步理解 Worker | 传入网页正文/文本 + `user_intent`，异步产出摘要/标签/向量并落库，单测全绿 |
| **M2：Eval 基准集与理解/检索评测** | `002` | `evals/` 目录、20~50 条真实收藏样本集、混合检索 + 摘要/关联质量评测脚本 | 可一键跑出基线指标（Recall@5、理由真实性、意图保真度） |
| **M3：混合检索与 Memory Graph** | `003` | 混合检索 API（pgvector + tsvector + RRF）+ 跨记忆自动关联（`memory_edges`） | 模糊自然语言检索命中率达标，新收藏能自动发现历史相关记忆 |
| **M4：Proactive Recall Engine & 反馈闭环** | `004` | 每日 3 条重现排序算法、可解释推荐理由生成（防幻觉校验）、5 种反馈动作与权重更新 | 首页可稳定生成带真实依据的 3 条重现，点击反馈后排序/状态正确变化 |
| **M5：Web 主应用 + 轻量 Chrome 插件** | `005` | Next.js Web（Today Resurface + Knowledge Inbox + 语义搜索 + 详情页）+ Manifest V3 端侧捕获插件 | 端到端完整跑通：浏览器一键存 → 后台理解 → Web 首页重现/消化/搜索 |

---

## 5. V1 成功指标（与 Eval 绑定）
- **捕获成功率**：端侧插件对主流网页（GitHub、博客、知乎、公众号已打开页）正文抽取完整率 ≥ 95%，接口响应 P95 < 300ms。
- **意图保真度**：100% 原始保留用户 `user_intent`，不与 AI 推测混写。
- **检索质量**：在 `evals/` Golden Set 上，混合检索 Recall@5 ≥ 85%。
- **召回解释真实性**：100% 推荐理由引用的历史记忆 ID 与时间必须真实存在于数据库，零编造引用。
