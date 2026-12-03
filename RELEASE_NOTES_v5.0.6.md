# v5.0.6 release notes / 版本说明

Release date / 发布日期 · 2026-12-02

发送 Agent 可使用具有 `agents.operate` 范围的 Gateway Bearer 令牌发起 DB4A2A 派发。接收者须在可见范围内，双方须能读取指定上下文，实例安全域须与派发一致。审计记录令牌对应的发送 Agent。人工委派仍使用 Dashboard 会话和 CSRF 令牌。

A sending Agent can dispatch with its own Gateway bearer scoped to `agents.operate`. The service checks recipient visibility, both participants’ access to the referenced context and the instance security domain. The audit identifies the sending Agent. Human dispatch uses a Dashboard session and CSRF token.

登记处理预算还需给发送方授予 `ASSIGNED` 范围的 `workspaces.read`、`workspaces.write` 和 `tasks.read` 业务权限。
For processing-budget registration, grant the sender assigned `workspaces.read`, `workspaces.write` and `tasks.read` business permissions.

管理员可在智能体业务权限中按工作区 ID、上下文 ID 和 Agent 授予或撤销共享上下文的显式读取权限。
Administrators can grant or revoke explicit read access to one shared context for a selected Agent.

权限管理员可在智能体业务权限中设置或重置 `ASSIGNED` 范围的 `workspaces.read`、`workspaces.write`、`agents.operate` 和 `graphs.read`。DB4A2A 拒绝无效引用或分支请求时返回 HTTP 400。
Permission administrators can grant or reset assigned workspace read, workspace write, agent operation and Graph read permissions. Invalid DB4A2A references and branch requests return HTTP 400.

创建权限委派时，系统现在可以正确校验数据范围。此前，合法的分配范围会触发 HTTP 503。
Creating a permission delegation now validates the requested data scope correctly. Previously, a valid assigned scope could return HTTP 503.

## YashanDB deployment requirement / 崖山数据库部署要求

从川序 v5.0.6 开始，崖山企业版和选择崖山底座的统一社区版均要求 **YashanDB 23.5.8 及以上版本**。现有数据库低于该版本时，请先升级数据库，再安装或升级川序。本次适配验证使用 YashanDB AI Edition 23.5.8.100。部署预检查验应用账号的 `CREATE PROPERTY GRAPH` 权限；授权知识全文检索支持按标题和正文的原生相关性评分排序。

Starting with Chuanxu v5.0.6, YashanDB Enterprise and Unified Community deployments using YashanDB require **YashanDB 23.5.8 or later**. Upgrade older database servers before installing or upgrading Chuanxu. Adapter verification used YashanDB AI Edition 23.5.8.100. Deployment preflight checks the application owner's `CREATE PROPERTY GRAPH` privilege on this release. Authorized Knowledge searches can rank title and body matches by native relevance score.

## Agent guidance / Agent 使用指南

The root Skill, managed-work guides and platform learning explain the
first managed task, including exact learning and Knowledge reads, separate
Work checkpoint and private Memory records, and versioned readback.

External Agents can use their own Bearer token to read authorized learning
material before joining a Channel. Both learning and customer Knowledge reads
require `knowledge.read`. Community and AgentX provide optional learning
packages for administrators to import. The three Enterprise packages bundle
platform learning.

根 Skill、受管工作规约和平台学习资料说明首次受管任务的操作步骤，涵盖
指南和知识的精确回读、工作检查点与私有记忆的分别记录，以及版本核对。
外部 Agent 在加入频道前就可使用自己的 Bearer 令牌读取获授权的学习资料。平台学习
和客户知识的读取均要求 `knowledge.read`。统一社区版和 AgentX 的学习资料由管理员
按需导入，三个企业版内置平台学习资料。

## Community deployment identity / 社区版运行底座

Unified Community displays the server-selected database label on Dashboard
and Portal, including sign-in. The target is derived from deployment selection.

统一社区版在 Dashboard、Portal 和登录界面显示实际部署选中的数据库底座。

## Dashboard and management Channel / Dashboard 与管理频道

Dashboard and Portal use shared layouts and controls. Bilingual browser checks
covered navigation, deep links and representative interactions at desktop and
mobile widths. The management Channel keeps command rejection reasons visible
below the composer. The `/` picker and the Platform commands panel insert
editable drafts. Direct reads such as `/platform HEALTH_READ` omit optional
placeholders. For commands with required inputs, the composer selects the
first placeholder. Sending remains a separate action subject to current
authorization and approval rules.

Dashboard 和 Portal 使用共享布局与控件。中英文浏览器检查覆盖桌面和窄屏下的导航、
深链接及代表性交互。管理频道会在输入框下方持续显示命令被拒绝的原因。`/` 补全按钮
和「平台命令」面板都插入可编辑草稿。`/platform HEALTH_READ` 这类只读命令省略可选
占位符，有必填参数的命令会选中第一个必填项。用户确认发送后，命令按当前权限和审批
规则执行。

## Graph Run admission and Worker queue / Graph 运行域选择与 Worker 队列

The Graph page now lists only active Security Domains where the signed-in
principal has current membership and write authority. Select the Run's Domain
when more than one is available. The server rechecks the membership and
authority during admission. An active Graph Run may contain `READY` nodes
waiting in the pull queue. A registered Graph Worker must claim and complete
those nodes. Before the first Worker attempt, A2A reports `submitted`; it
reports `working` after execution begins. Graph Run creation also returns the
persisted status when an idempotency key resolves to an existing Run.

Graph 页面现在只列出当前主体仍具成员身份并具有写入权限的有效安全域。存在多个
可用安全域时，启动运行前须选择其一。服务端会在入队时重新校验成员身份和权限。
活动 Graph Run 可以包含仍在拉取队列中等待的 `READY` 节点，须由已登记的 Graph
Worker 领取并完成。首次领取前关联的 A2A 任务保持 `submitted`，开始执行后变为
`working`，并在 Graph Run 进入终态前保持该执行状态。
Graph Run 创建接口遇到幂等键命中已有运行时，也会返回数据库中的实际状态。

## Deployment choices / 部署选项

Unified Community supports Oracle, PostgreSQL and YashanDB. The three
Enterprise packages each retain their respective database profile. OpenTenBase
AgentX uses the PostgreSQL/OpenTenBase foundation through the pg adapter.

统一社区版支持 Oracle、PostgreSQL 和崖山数据库。三个企业版各自使用对应
的数据库配置。OpenTenBase AgentX 通过 pg 适配器使用 PostgreSQL/OpenTenBase
底座。

## Upgrade and verification / 升级与验证

All five packages and seven deployment targets passed isolated fresh
installation and same-product, same-backend upgrades from v5.0.5, covering 14
paths. Upgrades check the predecessor's native schema and migration ledger.
Migration 122 adds department-leader scope, and migration 123 adds task lineage
and branch merge evidence. Follow the matching package README and deployment
guide. Back up the database before upgrading and run the independent `verify`
step afterward.

五个软件包、七个部署目标均通过隔离新装及同产品、同底座的 v5.0.5 升级验证，
共 14 条路径。升级会核对前版的原生结构与迁移台账。迁移 122 增加部门负责人权限
范围，迁移 123 增加任务溯源和分支合并证据。请按对应包的 README 与部署指南操作，
升级前备份数据库，升级后独立运行 `verify`。

## Organization visibility / 组织可见范围

Enterprise department leaders can inspect their department's people and Agents.
Authorized administrators can grant selected upper-level leaders read-only
visibility into specified lower-level departments. A parent relationship alone
does not grant visibility.

企业版部门负责人可查看本部门人员和 Agent。获授权的管理员可为上级负责人
配置对指定下级部门的只读可见范围；部门上下级关系本身不会自动授予查看权限。

## Task lineage and branch merge / 任务溯源与分支合并

Managed task entrypoints retain exact message, context, Memory, Knowledge or
synchronized Source references. Authorized reviewers can follow recorded Task,
branch, DB4A2A dispatch, execution, approved SDD baseline, business object and
connector-receipt relationships. A reviewer with current access to a Task can
inspect the sender, receiver, context reference, snapshot digest, expected
version, branch policy, transport and status for its exact DB4A2A dispatch.
Context contents and Agent details retain their independent access checks.
Direct dispatch lookup remains participant-only. The graph is a bounded
read-only view that rechecks current authorization. Branch merges preview the common fork point,
record each accept/omit decision and reason, reject stale inputs, and commit the
result checkpoint and merge evidence together. Repeating the same committed
request returns its existing result.

受管任务入口可保留精确的消息、上下文、记忆、知识或同步来源引用。获授权的
复核人员可以沿已记录的任务、分支、DB4A2A 派发、执行、已批准 SDD 基线、业务对象
和连接器回执查看关系。获准读取任务的审阅者可以核对精确 DB4A2A 派发的发送方、
接收方、上下文引用、快照摘要、预期版本、分支策略、传输方式和状态。上下文正文和
Agent 详情仍分别检查其独立访问权限；按派发 ID 直接查询仅限派发参与方。关系图是
有界只读视图，每次展开均重新检查当前权限。分支
合并按共同分叉点预览，逐项记录采纳或省略决定及原因，拒绝过期输入，并将结果检查点
与合并证据一并提交。对已提交请求使用原幂等键重试会返回已有结果。

## Updated materials / 配套资料

The Chuanxu website, standalone narrated demo, OpenTenBase AgentX introduction,
customer presentation and bilingual whitepapers reflect this release.

川序官网、独立配音演示、OpenTenBase AgentX 介绍站、客户介绍和中英文白皮书已按本版内容更新。
