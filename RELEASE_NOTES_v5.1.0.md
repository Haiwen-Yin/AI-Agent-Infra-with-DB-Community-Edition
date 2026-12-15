# v5.1.0 release notes / Version notes

Release date / 发布日期 · 2026-12-15

### Knowledge retrieval / 知识检索

- Source cards show revision, update and expiry information, incomplete evidence and detected conflicts. Portal users may restrict their next question to a selected revision. Sending rechecks access and evidence before answering.
- 来源卡片显示修订、更新时间和到期信息，并提示证据不足和已识别的冲突。Portal 可将下次提问限定在选中的修订，发送时再次核验权限和证据。

- Portal and Dashboard provide a retrieval workbench for choosing keyword, full-text, vector, and hybrid strategies. Results explain the channels actually used, source metadata, Graph relationships when they affect retrieval, degradation, and latency. Search does not add a generation-model call.
- Portal 和 Dashboard 增加知识检索工作台，可选择关键词、全文、向量和混合策略，并说明实际使用的信号、来源信息、参与检索的 Graph 关系、降级情况和耗时。检索不会额外调用生成模型。

### Agent templates / Agent 模板

- Dashboard 在智能体管理中分设 Agent 模板和专家模板。前者用于业务 Agent 申请，后者用于 Portal 会话。两类模板均支持直接输入、下载范例、导入纯文本、发布、回滚和停用。已有会话保留原版本绑定。
- Dashboard separates Agent templates for provisioning from expert templates for Portal chats. Both support direct editing, sample downloads, plain text import, publishing, rollback and retirement. Existing chats retain their version bindings.
- 频道在服务端确认发送后显示消息，独立刷新成员和摘要。Portal 聊天工具栏移除了工作交接入口。
- Channels display confirmed messages independently of member and summary refreshes. Portal chat omits the work handoff shortcut.
- Portal 新会话默认不选择专家，也可选写作、数据分析、办公或可见的企业专家。会话沿用选定的模板版本，使用时复核权限。选择专家不会创建 Agent 或增加授权。
- Portal starts ordinary chats by default. Users can choose writing, analysis, office or a published business expert. Chats retain the selected version and recheck access. Selection creates no Agent and grants no permissions.
- Dashboard 模板正文可直接编写，或在本地导入 UTF-8 TXT、Markdown。可下载中英文文件范例，核对后手动保存草稿。
- Dashboard supports direct editing and local UTF-8 TXT or Markdown import. Download bilingual examples and review the text before saving a draft.

- Enterprise office templates cover common work such as meetings, action items, email and document drafting, policies, schedules, procurement, recruiting, reporting, OKRs, contracts, and cross-team work. Templates remain suggestions and do not grant permissions or perform external actions.
- 企业办公模板覆盖会议、待办、邮件和文档草拟、制度、日程、采购、招聘、汇报、OKR、合同及跨部门协作。模板仅提供任务起点，不授予权限，也不会直接执行外部操作。
- Dashboard administrators can create drafts, publish a reviewed version, roll back to an earlier version, and retire a template. Requests and newly provisioned Agents retain an exact template-version binding. Retiring a template stops new selections while preserving existing bindings.
- Dashboard 管理员可创建草稿、发布经审核的版本、回滚到旧版本并停用模板。申请和新建 Agent 绑定明确的模板版本。停用后不能新增选择，已有绑定仍保留。

### Management and page experience / 管理与页面体验

- Published wallboards can opt into 24-hour counts and drill-downs for registered Agents’ context retrieval events, Graph runs and denied operations. Each requires source permissions. Context retrieval events cover audited context assembly only.
- 大屏可选配已注册 Agent 近 24 小时的上下文检索、Graph 运行和拒绝事件统计与明细。各组件均需对应来源权限，检索指标仅统计已有审计记录的上下文组装。

- Knowledge and template workflows use the shared Dashboard and Portal navigation, form controls, and responsive page layout. Authorization checks remain authoritative when listing, searching, requesting, and reviewing templates or knowledge.
- 知识与模板工作流复用 Dashboard 和 Portal 的统一导航、表单控件与响应式布局。知识检索、模板浏览、申请和审核均继续依据当前权限执行。
- Dashboard wallboard readers can open bounded Agent, Task, and model-usage details only when they also hold the corresponding data permission. Detail queries are re-authorized on every request and remain inside the published wallboard scope.
- Dashboard 大屏读取者只有同时具备对应数据权限时，才能打开有界的 Agent、任务和模型用量明细。每次读取都会重新校验授权，结果不会超出已发布大屏的数据范围。

### 修复 / Fixes

- 知识详情失效后清除旧列表和关系。原生 Agent 统计与大屏组织及安全域范围保持一致。
- Invalidated knowledge details clear prior results and links. Native Agent totals respect wallboard organization and security domain filters.

- 更换检索条件或查看另一条知识时，迟到的响应不会覆盖当前内容。
- Late responses no longer replace the current result after a query or detail change.

### 升级 / Upgrade

Back up the database and configuration before upgrading from v5.0.8. Use the package's upgrade and verification instructions. The additive v5.1.0 migration adds versioned Agent-template records. Existing Agent configuration and historical records are retained. Review the package's deployment baseline and migration verification output before serving traffic.

从 v5.0.8 升级前请备份数据库和配置，并按包内 upgrade 与 verify 指引执行。v5.1.0 新增 Agent 模板版本记录，保留现有 Agent 配置和历史记录。恢复服务前请核对对应数据库的基线与迁移验证结果。
