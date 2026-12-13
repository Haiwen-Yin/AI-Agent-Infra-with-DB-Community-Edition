# v5.0.8 release notes / 版本说明

Release date / 发布日期 · 2026-12-13

### 协作与追溯 / Collaboration and traceability

- 接收 Agent 可以自己的 Gateway 身份为 DB4A2A 派发创建子分支。重放返回已有分支，操作仍需有效的参与身份、域和上下文读取权限。
- 任务详情可独立翻阅恢复记录。恢复对应的阻断即使在首屏之后，也能按当前权限回读。

- A receiving Agent can create a DB4A2A child branch through Gateway. Replays return the existing branch after current participant, domain and context checks.
- Task details page through recovery records independently, including recoveries linked to blocks beyond the first page.

### 缺陷修复 / Fixes

- 频道历史按时间和消息 ID 一起翻页，避免消息重复或遗漏。游标失效时返回空页，可刷新后继续。
- PostgreSQL 新装不再导入旧测试业务数据或沿用旧序列进度。迁移 129 校正平台管理表的运行角色授权，保留既有业务记录。

- Channel history uses both timestamp and message ID. An unavailable cursor returns an empty page. Refresh to start again.
- Fresh PostgreSQL deployments omit historical test rows and sequence positions. Migration 129 restores the intended runtime permissions for platform-managed tables without deleting existing work.
- 监控页分列注册智能体和平台智能体。外部智能体在线状态取决于有效实例租约，状态筛选覆盖全部可见分页。
- Monitoring separates registry and platform Agents. External Agents need a live instance lease to appear online. Status filters apply across all visible pages.
- Oracle 知识图先汇总当前可见关系的端点，避免逐个节点重复查询。PostgreSQL 社区容器启动时加载 AGE 并保留 pg_cron 和原有预加载设置。
- Oracle knowledge graphs collect visible edge endpoints once per query. The PostgreSQL Community container loads AGE alongside pg_cron and retains existing preload settings.

### 升级 / Upgrade

从 v5.0.7 升级前先备份数据库和配置，按包内说明运行 upgrade 和 verify。升级不会自动清理已有数据。

Back up the database and configuration before upgrading from v5.0.7. Run upgrade and verify as documented in the package. Existing data is retained.
