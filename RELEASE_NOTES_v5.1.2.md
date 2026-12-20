# v5.1.2 Release Notes

Release date / 发布日期 · 2026-12-20

### Core updates / 核心升级

- A host policy can enable versioned encryption for configuration, Graph state and response replay independently. Keep historical keys available while migrating existing data. The configuration rewrap command previews changes by default.
- 宿主机策略可以分别为配置、Graph 状态和响应回放启用版本化加密。迁移存量数据期间请保留历史密钥。配置重封装命令默认只预览变更。

- Offline package verification and upgrade staging use the same operator policy. Available signature profiles are Ed25519, Ed25519 with ML-DSA-65, and ML-DSA-65. Hybrid verification requires both signatures.
- 离线验包和升级暂存共用管理员配置的信任策略，可选择 Ed25519、Ed25519 与 ML-DSA-65 混合签名或 ML-DSA-65。混合模式要求两份签名均通过验证。

- Managed Graph imports recheck the publisher during preview and import. The result remains a draft subject to authorization and review.
- Graph 在预览和导入时分别核验受管签名。导入结果仍为草稿，沿用现有权限和审核流程。

- Enterprise administrators can request key rotation for one Agent or a managed group. Replay writers coordinate through database leases. Authorized auditors can export signed rotation evidence and a report that separates software checks from declared device records.
- 企业版支持单个或批量 Agent 密钥轮换申请。回放写入节点通过数据库租约协调。授权审计人员可导出签名轮换证据和密码合规报告，分别查看软件自检和运维登记的设备资料。

- Enterprise replay administrators can register backup digests per writer policy version and check key retention. The check records blocking reasons. It cannot delete provider keys or release holds.
- 企业版回放管理员可按写入策略版本登记备份摘要，检查旧密钥的保留依赖。系统记录阻断原因，不删除提供方密钥或解除保留。

- The Dashboard reports observed transport status. An unknown hop remains unverified. Local software checks do not establish external KMS interoperability, hardware certification or end-to-end post-quantum protection.
- Dashboard 按链路显示已观测的传输状态，未知链路保留未验证标识。软件自检无法证明真实外部 KMS 互操作、硬件认证或端到端抗量子保护。

### Fixes / 修复

- PostgreSQL Agent login provisioning and renewal now exclude the five cryptographic control tables from runtime permissions.
- PostgreSQL 创建或更新 Agent 登录身份时，运行角色不再获得五张密码管理表的访问权限。

- Agent Pool enrollment checks the receipt, host policy and storage mount at activation. Enter bootstrap tokens at the hidden prompt or pipe them with `--token-stdin`. A replacement token takes over heartbeats only after activation.
- Agent Pool 激活时复核签到记录、主机策略和存储挂载。引导令牌可在隐藏提示中输入，也可使用 `--token-stdin` 从管道读取。新令牌激活后，旧令牌停止接收心跳。

- A confirmed drain transfers only pending work that has never started. Claimed work with an expired lease follows the existing reconciliation process. A revoked A2A endpoint cannot claim new work, renew an existing lease or publish a late result.
- 节点排空经审批后只转移尚未启动的待处理任务。已领取但租约过期的任务进入原有核对流程。撤销 A2A 端点后，禁止领取、续租和提交迟到结果。

- Graph results hide encrypted state even when the original field schema is unavailable. Importing another workflow version preserves its edge references.
- Graph 结果在缺少原始字段定义时仍隐藏加密状态。再次导入工作流版本时保留该版本的连线引用。

### Upgrade guidance / 升级说明

- Upgrade from v5.1.1 using its existing verification procedure. Provision trust separately before enabling managed verification. A matching SHA-256 checksum alone cannot authenticate the publisher.
- 从 v5.1.1 升级时使用原有验签流程。在开启受管验签前请独立配置信任策略。仅凭 SHA-256 校验值一致无法确认发布者身份。

- Back up private configuration, keys and the database. Follow the [migration guide](docs/migration.md) and verify historical reads before retiring any key. Native runtime verification covers Linux x86-64 only.
- 分别备份私有配置、密钥和数据库。按[迁移指南](docs/migration_zh.md)核验迁移记录，在退役密钥前确认历史数据可读。原生运行时验证仅覆盖 Linux x86-64。
