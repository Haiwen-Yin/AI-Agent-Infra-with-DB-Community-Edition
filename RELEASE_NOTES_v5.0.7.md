# v5.0.7 release notes / 版本说明

Release date / 发布日期 · 2026-12-10

## 中文

- 在任务详情按执行尝试查看实际检索、上下文组装、输入回执、模型请求、执行结果和恢复证据。旧任务保留有记录的阶段，读取遵守当前资源授权。
- 知识候选可引用固定来源版本中的精确行范围。引用随审核和发布保留，可在任务溯源和交接中按当前授权回读。固定 Git 文本支持打开对应提交的原文。
- 缺陷任务可关联复现步骤、OpenSpec 场景、修复提交及各目标的复测记录。独立审阅人用当前证据和确切的软件包摘要作结案决定。
- 已登记的外部 Agent 可由新实例预检、回读并确认检查点。接收回执绑定原工作、旧实例、新实例和检查点修订。
- 显式选择的连续回合可复用符合条件的上下文准备结果。动态混合检索重新运行，每次模型发送继续用独立输入和用量回执。

从 v5.0.6 升级时，部署入口核对现有迁移账本及实际结构。对于仍在 v5.0.6 初始切换迁移节点的环境，升级应用该版本后续缺失的迁移。

### 缺陷修复

- PostgreSQL 的 Agent 注册与重注册保持上下文授权表的内部访问边界和授权视图的只读权限。升级通过迁移 128 校正受旧版注册影响的数据库授权。

## English

- Open a task attempt to review recorded retrieval, context preparation, input receipts, model transport, execution outcome, and recovery. Current resource authorization applies to each stage.
- Cite exact lines from an immutable source revision in a Knowledge candidate. Review and publication retain the binding. Task lineage and handoffs can resolve authorized citations, including a link to pinned Git text.
- Connect defect Tasks and Steps to reproduction evidence, the OpenSpec scenario, the fix commit, and original regression outcomes. Independent review checks the current evidence and exact tested package digests.
- An enrolled external Agent can preflight a replacement instance, read the committed checkpoint, and acknowledge the pinned revision. The durable receipt binds the existing Work and both instances.
- Eligible, explicitly selected continuations can reuse context preparation. Dynamic hybrid search runs against current data. Each model send retains its own input and usage observations.

Upgrades from v5.0.6 validate the recorded migration hashes and actual schema. Installations at the initial v5.0.6 cutover apply any remaining migrations in that release's tail.

### Defect fixes

- PostgreSQL Agent enrollment and re-enrollment preserve the internal context-grant table boundary and the authorized view's read-only permissions. Migration 128 repairs database privileges affected by legacy enrollment.
