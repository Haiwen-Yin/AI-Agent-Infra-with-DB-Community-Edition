# v5.1.3 Release Notes

Release date / 发布日期 · 2026-12-22

### Core updates / 核心升级

- 管理大屏可切换到全屏汇报，集中展示授权范围内的在线规模、运行计划、风险与用量趋势。数据缺失时显示不可用，按 Esc 返回。监控页可直接定位停滞清单与未确认通知。
- Present the published operations view full screen with authorized Agent counts, active plans, risks and usage trends. Missing values stay unavailable. Press Esc to return. Monitor links to the inventory and unacknowledged notifications.

- 对已授权的 GitHub 固定提交，可按符号或两个快照的差异查询定义、调用线索和源码行号。查询复核当前访问权限，并按预算截断。Python 使用 AST，脚本与 SQL 的词法线索仅供复核。推断调用和建议测试均不能证明实际执行。
- Query authorized, pinned GitHub snapshots by symbol or revision difference. Results include definitions, potential callers and source lines, with current access checks and budget limits. Python uses AST parsing. Script and SQL matches are lexical hints. Inferred calls and suggested tests do not establish execution.

### Fixes / 修复

- 通知接口暂时不可用时，监控页继续展示可用的运行数据，并明确提示通知不可用。
- Monitor preserves available runtime metrics and marks unavailable notifications when that source fails.

### Upgrade / 升级

- 从 v5.1.2 升级前请备份数据库、配置和密钥。安装程序复核既有迁移记录和校验值，本次升级不新增 SQL 步骤。
- Back up databases, configuration and keys before upgrading from v5.1.2. The installer verifies existing migration records and checksums. This upgrade adds no SQL steps.
