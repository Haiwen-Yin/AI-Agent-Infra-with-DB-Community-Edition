# v5.1.5 Release Notes

Release date / 发布日期 · 2026-12-30

### Core updates / 核心升级

- 控制台按运行、知识与工作、编排与协作、治理和管理组织导航。只有获准访问的页面才会显示。窄屏可横向浏览导航。
- Dashboard groups authorized pages by operations, knowledge and work, orchestration and collaboration, governance and administration. Navigation scrolls horizontally on narrow screens.
- 在工作交接中选择工作契约，可对照原始目标和当前修订，查看约束、验收条件与核验方法的变化。对照结果不代表任务已经通过验收。
- Select a contract in Work continuity to compare its original and current objectives, constraints, criteria and verification methods. A comparison does not certify completion.

- 修订或遗忘个人记忆前，页面展示两跳内有权读取的关联记忆和工作契约，两类各最多 12 条。确认时再次核对，变化后须重新查看。
- Before editing or withdrawing a personal memory, review up to 12 accessible related memories within two hops and 12 linked work contracts. The page rechecks the review on submission.
- 接续工作以当前版本为准，首版仅供追溯。使用同轮上下文复用时，系统重新核对分支、来源版本和权限。执行详情列出获准读取的来源版本、检查点和恢复请求。模型缺报的用量显示为未知。
- Resumed work follows current requirements. The original is retained for reference. Same-turn reuse rechecks the branch, source revisions and access. Inspect authorized revisions, checkpoints and recovery requests in execution details. Missing model usage remains unknown.
- Desktop 发送结果不明时保留草稿，点击核对会先读取历史。请确认消息是否送达，再决定是否重发。企业版的频道与私聊仍需单独授权。社区版仅提供 Portal。
- Desktop retains the draft after an uncertain send. Select Review to check history before resending. Enterprise channels and direct chat require separate permissions. Community provides Portal only.

### Upgrade / 升级

本次从 v5.1.4 升级没有新增表结构变更。升级后仍需运行 verify，使用原有任务和账号核对权限及接续结果。
There is no schema delta from v5.1.4. Run verify after upgrading and check access and task continuity with existing accounts.

从 v5.1.4 升级前备份应用、配置和数据库。保留原有迁移记录，并校验记录与实际对象。
Back up the application, configuration and database before upgrading from v5.1.4. Retain the migration history and verify it against the installed objects.
