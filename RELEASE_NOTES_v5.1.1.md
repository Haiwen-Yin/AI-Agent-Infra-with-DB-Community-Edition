# v5.1.1 Release Notes

Release date / 发布日期 · 2026-12-17

### Core updates / 核心升级

- Linux x86-64 platform packages include a relocatable Python 3.14 runtime and offline backend profiles. The selected Oracle, PostgreSQL or YashanDB profile is isolated inside the installation and checked before startup.
- Linux x86-64 平台包内置可迁移的 Python 3.14 运行时和离线数据库驱动配置。Oracle、PostgreSQL、YashanDB 各自使用隔离配置，启动前会校验运行时文件。

- The management wallboard adds selectable 7-day and 14-day usage trends. It identifies incomplete price coverage, mixed currencies and bounded query results while retaining authorized scope checks.
- 管理大屏增加 7 天和 14 天用量趋势。对价格数据不完整、多币种和有界查询结果作出提示，并保留现有授权范围检查。

### Fixes / 修复

- Unpriced requests no longer appear as zero cost in the wallboard's usage summary.
- 大屏用量汇总不再把未计价的请求显示为零成本。

- Runtime integrity checks reject missing, changed or unexpected bundled files before service startup or dependency setup.
- 服务启动或依赖安装前会校验运行时完整性，并拒绝缺失、改动或多出的文件。

- Local Linux Agent isolation now maps the database UID/GID lease into the bubblewrap user namespace and uses a systemd DynamicUser with a private per-instance StateDirectory. Host Manager records and releases the lease without modifying system account databases, and only reports ACTIVE after observing the isolated workload process.
- Linux 本机 Agent 隔离现将数据库 UID/GID 租约映射到 bubblewrap 用户命名空间，并通过 systemd DynamicUser 和每实例私有 StateDirectory 提供宿主身份与状态目录。Host Manager 记录并回收租约时不会修改系统账号数据库；只有观察到实际隔离工作进程后才报告 ACTIVE。

### Deployment / 部署

This release requires YashanDB 23.5.8 or later. Platform runtime support in this release is limited to the natively checked Linux x86-64 target. Other operating system and architecture combinations require their own native builds and acceptance before support is claimed.

本版本要求 YashanDB 23.5.8 及以上。平台内置运行时目前限于已完成原生检查的 Linux x86-64。其他操作系统和架构须完成对应原生构建及验收后才能声明支持。

Database schema remains compatible with v5.1.0. Upgrades verify the registered v5.1.0 schema and do not replay historical SQL.

数据库结构与 v5.1.0 保持兼容。升级会核验 v5.1.0 Schema，不会重放历史 SQL。
