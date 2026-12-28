# v5.1.4 Release Notes

Release date / 发布日期 · 2026-12-28

### Core updates / 核心升级

- 同一任务轮次中，工具可以复用已验证的上下文准备结果。复用前核对权限、分支、来源修订和工具输入。知识检索合并关键词与标题查询，保留各自的排序和数量上限。
- Tools can reuse validated context preparation within a task turn. Permissions, branch, source revisions and tool inputs are checked before reuse. Keyword and title retrieval share one database round trip and retain separate rankings and limits.

- 企业版员工可在 Desktop 使用 Portal。只有具备 Dashboard 入口权限的员工才能按业务授权访问频道和原生 Agent 私聊。私聊记录与频道分开，归属转移不移交原所有者的历史。
- Enterprise employees can use Portal in Desktop. Channels and private native Agent conversations require Dashboard access and current business permissions. Private history stays separate from channels and does not transfer to a new owner.

- 企业版可为固定内网 IPv4 生成 HTTPS 证书，在“密码与信任”导出 Desktop 连接配置。员工通过可信渠道核对站点指纹，无需安装系统根证书。原 HTTP 网页部署保持兼容，Desktop 仅连接 HTTPS。
- 拥有 `platform.manage` 权限的管理员可在 Dashboard“密码与信任”查看 HTTPS 端口和站点证书指纹，并修改公布的 HTTPS 端口。本机 TLS 终止模式变更需重启服务后生效。反向代理模式还需由代理管理员同步设置入口监听端口。代理指纹来自当前 HTTPS 入口只读观测，需独立核对。
- Enterprise installations can generate an HTTPS certificate for a fixed intranet IPv4 address. Export a Desktop profile from Cryptography & trust and confirm its fingerprint independently. Existing HTTP web deployments remain compatible. Desktop requires HTTPS.
- Administrators with `platform.manage` can view the HTTPS port and site certificate fingerprint in Dashboard's Cryptography & trust area, and change the configured public port. Locally terminated TLS requires a service restart. Reverse-proxy listeners remain managed by the proxy. Its displayed fingerprint is a read-only observation and must be independently confirmed.

- 外部 Agent 可为项目工作树绑定任务、分支和下一步便笺。换框架时重新认证，核对原始目标和检查点。未决发送需先对账。
- External Agents can link a project worktree to a task, branch and next-action note. Authenticate again when switching frameworks and review the original goal and checkpoint. Reconcile uncertain sends before continuing.

- 个人、项目和团队可按规则预览工作便笺并提交记忆候选。规则可撤销或回退。本人可修订或逻辑遗忘记忆，保留受控历史。获授权恢复时创建新版本。
- Personal, project and team rules support note previews and memory proposals for review. Rules can be revoked or rolled back. Owners can edit or withdraw memories while retaining controlled history. Authorized recovery creates a new version.

- 模型网关返回所选渠道的配置编号和版本。向量请求可按实际编码字节分批，后台作业在发送结果未确认时暂停，等待对账。
- The model gateway reports the selected provider profile and version. Embedding requests can be split by encoded byte size. Background jobs pause for reconciliation when dispatch outcomes are uncertain.

### Fixes / 问题修复

- 修复首次配置 PostgreSQL 时数据库名写入错误字段的问题，默认端口沿用所选模板。
- The PostgreSQL setup wizard now writes the database name to the field read by the adapter and preserves the selected template’s default port.

### Upgrade / 升级

- 从 v5.1.3 升级前请备份数据库、配置和密钥。升级程序复核既有迁移账本和校验值，再新增会话轮次表和工作树绑定表。
- Back up databases, configuration and keys before upgrading from v5.1.3. The installer verifies the previous migration ledger and checksums before adding tables for conversation turns and worktree bindings.
