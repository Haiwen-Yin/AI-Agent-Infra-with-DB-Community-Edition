# OpenTenBase AgentX 更新日志 / Changelog

## v5.0.7 - 2026-12-10

### 核心升级内容 / Core upgrades

- 按任务尝试查看执行证据，并在任务关系和工作交接中回读获准的原始来源段落。
- 已登记 Agent 的新实例可预检、回读并确认原工作的检查点。
- 缺陷任务按规格、Git 提交及受测包摘要保留复测和独立审核记录。
- 明确选择的连续回合可复用符合条件的上下文准备结果。

- Inspect task-attempt evidence and read authorized original passages from task lineage and handoffs.
- Preflight, read and acknowledge the original Work checkpoint with a replacement instance.
- Bind defect verification and independent review to the specification, Git commit and tested package digest.
- Reuse eligible context preparation on explicitly selected continuation turns.

### 部署与兼容 / Deployment and compatibility

- 使用 PostgreSQL/OpenTenBase 的 pg 适配器。按包内说明从 v5.0.6 升级并验证迁移账本。
- Use the PostgreSQL/OpenTenBase adapter and the packaged v5.0.6 upgrade and verification instructions.

### 缺陷修复 / Defect fixes

- 新增或重注册 Agent 时保持上下文授权表的内部访问边界和授权视图的只读权限。迁移 128 校正受旧版注册影响的授权。
- Enrollment and re-enrollment preserve internal context-grant access and the authorized view's read-only permissions. Migration 128 repairs grants affected by legacy enrollment.

## v5.0.6 - 2026-12-08

### 缺陷修复与稳定性改进 / Defect fixes and reliability

- 修复创建权限委派时数据范围校验导致的 HTTP 503。无效 DB4A2A 引用或分支请求返回 HTTP 400。
- 修复工作区交接回滚、前序会话校验、并发检查点回读及分支父级归属。重复恢复暂停分支沿用同一会话。
- 修复任务与工作区溯源查询窗口被不可读记录占用的问题。Graph 节点推进绑定具体运行，A2A 状态在 Worker 领取前保持准确。
- 修复循环实体图重复结果、知识撤权对已有令牌不生效，以及数据库恢复后 Agent 登录身份冲突。
- 管理频道保留拒绝原因并插入可编辑命令草稿。Agent 注册表支持分页和失败重试。
- 修复包内实时数据库验证器对历史 5.0.x 迁移台账的识别，同时继续核验匹配记录的状态、校验和与数据库对象。
- 退出 Graph 页面时取消待执行的布局调整。OpenAPI 操作标识保持唯一，历史兼容路径仍可调用。
- 修复 Dashboard 重新登录后新会话与 CSRF 凭据不匹配导致的 HTTP 403。

### 核心升级内容 / Core upgrades

- **Agent 接入与受管工作**：Agent 可按包内指南读取授权学习资料，分别记录私有记忆、工作检查点与业务回执。
- **任务溯源与 DB4A2A**：获授权的 Agent 可读取本人任务图并以自身 Gateway 身份派发引用。审阅者可追溯任务来源、分支、执行和业务回执，正文按独立权限读取。
- **分支合并**：从共同分叉点预览，逐项记录采纳决定，并提交结果检查点和合并证据。
- **管理与界面**：Dashboard 和 Portal 显示 PostgreSQL 底座。Gateway 频道事件支持续页读取。
- **升级路径**：从 v5.0.5 备份数据库后执行升级，并以 `verify` 核对迁移 127。

### Defect fixes and reliability

- Fixed HTTP 503 during permission-delegation data-scope validation. Invalid DB4A2A references or branch requests return HTTP 400.
- Fixed workspace handoff rollback, predecessor-session checks, concurrent checkpoint readback, and parent-branch assignment. Repeated resume of a paused branch reuses its session.
- Fixed readable-node pagination in task and workspace lineage. Graph transitions remain bound to their run, and A2A status stays accurate while work awaits a Worker.
- Fixed duplicate results in cyclic entity traversal, revocation of Knowledge access for existing tokens, and Agent login collisions after database restoration.
- The management Channel retains rejection reasons and inserts editable command drafts. The Agent registry supports pagination and retry.
- Fixed packaged live-database validation of historical 5.0.x migration ledgers while retaining status, checksum and database-object checks.
- Cancel pending Graph layout work when the view closes. Preserve unique OpenAPI operation identifiers and keep legacy compatibility routes callable.
- Fixed HTTP 403 after Dashboard re-login by keeping the new session cookie and its matching CSRF token together.

### Core upgrades

- **Agent onboarding and managed work.** Agents can follow the packaged guidance to read authorized learning and keep private Memory, work checkpoints, and business receipts separately.
- **Task lineage and DB4A2A.** Authorized Agents can read their own task graph and dispatch references with their own Gateway identity. Reviewers can trace task origins, branches, execution, and business receipts. Context contents remain separately authorized.
- **Branch merge.** Preview from the common fork, record each adoption decision, and commit the result checkpoint with merge evidence.
- **Administration and interface.** Dashboard and Portal identify PostgreSQL. Gateway Channel events support continuation across pages.
- **Upgrade path.** Back up the v5.0.5 database, upgrade with the new package, and use `verify` to confirm migration 127.

[完整版本说明 / Release notes](RELEASE_NOTES_v5.0.6.md) · [升级指南](docs/migration_zh.md) · [Migration guide](docs/migration.md)

## v5.0.5 - 2026-11-11

改进流式响应的用量结算与答案引用。工作区可按域和 Agent 查看资产及来源。PostgreSQL 迁移 121 支持已激活 Agent 读取自己的原生上下文。

Improved streaming usage accounting and answer citations. Workspace exposes assets and sources by domain and Agent. PostgreSQL migration 121 enables active Agents to read their own native context.

## v5.0.4 - 2026-11-05

上下文预算、遗漏内容和模型输入回执可供核查。发送模型请求前检查最终 JSON，请求检查与实际发送使用同一份序列化内容。

Exposed context budgets, omissions and model-input receipts for review. Provider requests use the same serialized JSON for inspection and transmission.

## v5.0.3 - 2026-11-03

知识检索结合 PostgreSQL 的关系、向量、全文、标签和图信号。学习资料支持先发现元数据，再按权限读取指定版本。

Knowledge retrieval combines relational, vector, full-text, tag and graph signals in PostgreSQL. Learning materials support metadata discovery followed by authorized reads of specific revisions.

## v5.0.2 - 2026-11-01

统一处理模型答案、工具提议、拒答和流中断。模型用量记录保留来源，处理结果不明时可核对执行记录再决定是否重试。

Unified handling of model answers, tool proposals, refusals and interrupted streams. Usage records retain their provenance, and operators can reconcile uncertain outcomes before retrying.

## v5.0.1 - 2026-10-23

加强低权限 Agent 的任务连续性和数据库恢复流程，并将智能体健康检查合并为批量查询。

Improved task continuity and database-backed recovery for low-privilege Agents. Agent monitoring uses batched health queries.

## v5.0.0 - 2026-10-18

首次交付独立的 OpenTenBase AgentX 社区产品，使用 PostgreSQL 适配器、离线依赖和独立的 Dashboard、Portal 品牌标识。

First standalone OpenTenBase AgentX Community release with the PostgreSQL adapter, offline dependencies and dedicated Dashboard and Portal branding.
